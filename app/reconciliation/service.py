"""CSV settlement ingestion and deterministic payment reconciliation."""

import csv
import io
from datetime import date
from decimal import Decimal, InvalidOperation
from typing import Sequence

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models.payment import Payment
from app.models.reconciliation import (
    ReconciliationDiscrepancyRecord,
    ReconciliationReportRecord,
    ReconciliationResolutionRecord,
)
from app.reconciliation.schemas import (
    Discrepancy,
    PaymentSnapshot,
    ReconciliationReport,
    ResolutionCandidate,
    SettlementEntry,
)


class SettlementFileError(ValueError):
    """Raised when a settlement CSV cannot be interpreted safely."""


class ReconciliationService:
    REQUIRED_COLUMNS = {"payment_reference", "amount", "status"}
    COLUMN_ALIASES = {
        "reference": "payment_reference",
        "payment_ref": "payment_reference",
        "payment_id": "payment_reference",
        "biller_reference": "biller_reference",
        "amount_egp": "amount",
        "payment_amount": "amount",
        "payment_status": "status",
    }

    @classmethod
    def parse_csv(cls, csv_text: str) -> list[SettlementEntry]:
        if not isinstance(csv_text, str) or not csv_text.strip():
            raise SettlementFileError("Settlement file is empty")
        try:
            reader = csv.DictReader(io.StringIO(csv_text))
            if not reader.fieldnames:
                raise SettlementFileError("Settlement CSV has no header row")
            normalized_names = {
                field.strip().casefold(): cls.COLUMN_ALIASES.get(
                    field.strip().casefold(), field.strip().casefold()
                )
                for field in reader.fieldnames
                if field is not None
            }
            missing = cls.REQUIRED_COLUMNS - set(normalized_names.values())
            if missing:
                raise SettlementFileError(
                    f"Settlement CSV is missing required columns: {', '.join(sorted(missing))}"
                )
            entries: list[SettlementEntry] = []
            for line_number, row in enumerate(reader, start=2):
                normalized_row = {
                    normalized_names[key.strip().casefold()]: value
                    for key, value in row.items()
                    if key is not None
                }
                reference = (normalized_row.get("payment_reference") or "").strip()
                status = (normalized_row.get("status") or "").strip()
                amount_text = (normalized_row.get("amount") or "").strip()
                if not reference or not status or not amount_text:
                    raise SettlementFileError(
                        f"Settlement CSV row {line_number} has an empty required value"
                    )
                try:
                    amount = Decimal(amount_text)
                except InvalidOperation as exc:
                    raise SettlementFileError(
                        f"Settlement CSV row {line_number} has an invalid amount"
                    ) from exc
                if (
                    not amount.is_finite()
                    or amount < 0
                    or amount.as_tuple().exponent < -2
                ):
                    raise SettlementFileError(
                        f"Settlement CSV row {line_number} amount must be non-negative with at most 2 decimals"
                    )
                entries.append(
                    SettlementEntry(
                        payment_reference=reference,
                        amount=amount.quantize(Decimal("0.01")),
                        status=status,
                        biller_reference=(
                            normalized_row.get("biller_reference") or None
                        ),
                    )
                )
            return entries
        except csv.Error as exc:
            raise SettlementFileError(f"Invalid settlement CSV: {exc}") from exc

    @staticmethod
    def payment_snapshot(payment: Payment) -> PaymentSnapshot:
        # Team decision A-06 defines Payment ID as the canonical PayLink reference.
        return PaymentSnapshot(
            payment_reference=str(payment.payment_id),
            amount=Decimal(str(payment.amount)).quantize(Decimal("0.01")),
            status=str(payment.status),
        )

    @staticmethod
    def _normalize_biller_status(status: str) -> str:
        normalized = status.strip().casefold().replace(" ", "_")
        mapping = {
            "success": "Completed",
            "paid": "Completed",
            "completed": "Completed",
            "failed": "Failed",
            "refunded": "Failed",
            "rejected": "Failed",
            "not_received": "Failed",
            "no_payment": "Failed",
            "pending": "Unknown",
            "accepted": "Unknown",
            "unknown": "Unknown",
        }
        if normalized not in mapping:
            raise SettlementFileError(f"Unsupported settlement status: {status}")
        return mapping[normalized]

    @staticmethod
    def _normalize_paylink_status(status: str) -> str:
        """Compare equivalent final outcomes without rewriting stored states."""
        normalized = status.strip().casefold()
        if normalized in {"failed", "refunded"}:
            return "Failed"
        if normalized == "completed":
            return "Completed"
        if normalized == "unknown":
            return "Unknown"
        return status

    def reconcile(
        self,
        *,
        biller_name: str,
        settlement_date: date,
        payments: Sequence[PaymentSnapshot],
        settlement_entries: Sequence[SettlementEntry],
    ) -> ReconciliationReport:
        payment_by_ref = {item.payment_reference: item for item in payments}
        discrepancies: list[Discrepancy] = []
        candidates: list[ResolutionCandidate] = []
        matched_count = 0
        mismatch_count = 0
        unmatched_count = 0
        seen: set[str] = set()

        for entry in settlement_entries:
            if entry.payment_reference in seen:
                mismatch_count += 1
                discrepancies.append(
                    Discrepancy(
                        "DUPLICATE_SETTLEMENT_ENTRY",
                        entry.payment_reference,
                        None,
                        entry.status,
                        None,
                        entry.amount,
                        "The settlement file contains this payment reference more than once.",
                    )
                )
                continue
            seen.add(entry.payment_reference)
            payment = payment_by_ref.get(entry.payment_reference)
            if payment is None:
                unmatched_count += 1
                discrepancies.append(
                    Discrepancy(
                        "UNMATCHED_SETTLEMENT_ENTRY",
                        entry.payment_reference,
                        None,
                        entry.status,
                        None,
                        entry.amount,
                        "The biller settlement contains a payment not found in PayLink.",
                    )
                )
                continue

            biller_status = self._normalize_biller_status(entry.status)
            if payment.amount != entry.amount:
                mismatch_count += 1
                discrepancies.append(
                    Discrepancy(
                        "AMOUNT_MISMATCH",
                        entry.payment_reference,
                        payment.status,
                        biller_status,
                        payment.amount,
                        entry.amount,
                        "PayLink amount differs from the biller settlement amount.",
                    )
                )
                continue

            if payment.status == "Unknown" and biller_status == "Completed":
                candidates.append(
                    ResolutionCandidate(
                        payment_reference=payment.payment_reference,
                        target_status="Completed",
                        reason="Settlement confirms the biller received the payment.",
                    )
                )
                matched_count += 1
            elif payment.status == "Unknown" and biller_status == "Failed":
                candidates.append(
                    ResolutionCandidate(
                        payment_reference=payment.payment_reference,
                        target_status="Failed",
                        reason="Settlement explicitly reports the payment was not received.",
                        requires_wallet_release=True,
                    )
                )
                matched_count += 1
            elif self._normalize_paylink_status(payment.status) == biller_status:
                matched_count += 1
            else:
                mismatch_count += 1
                discrepancies.append(
                    Discrepancy(
                        "STATUS_MISMATCH",
                        entry.payment_reference,
                        payment.status,
                        biller_status,
                        payment.amount,
                        entry.amount,
                        "PayLink and biller report different final outcomes; support review is required.",
                    )
                )

        # These states have not reached the biller yet (or were rejected
        # before funds/payment submission), so their absence from settlement is
        # expected and must not inflate unmatched counts.
        pre_biller_statuses = {"Initiated", "FundsHeld", "Rejected"}
        for payment in payments:
            if (
                payment.payment_reference not in seen
                and payment.status not in pre_biller_statuses
            ):
                unmatched_count += 1
                discrepancies.append(
                    Discrepancy(
                        "PAYLINK_PAYMENT_MISSING_FROM_SETTLEMENT",
                        payment.payment_reference,
                        payment.status,
                        None,
                        payment.amount,
                        None,
                        "PayLink has no matching settlement row; absence alone does not prove non-receipt.",
                    )
                )

        return ReconciliationReport(
            biller_name=biller_name,
            settlement_date=settlement_date,
            total_entries=len(settlement_entries),
            matched_count=matched_count,
            mismatch_count=mismatch_count,
            unmatched_count=unmatched_count,
            discrepancies=tuple(discrepancies),
            resolution_candidates=tuple(candidates),
        )

    @staticmethod
    def persist_report(
        db: Session,
        report: ReconciliationReport,
        source_hash: str | None = None,
    ) -> int:
        """Persist a report once per biller/day/source-file fingerprint."""
        report_id, _created = ReconciliationService.persist_report_idempotently(
            db, report, source_hash=source_hash
        )
        return report_id

    @staticmethod
    def persist_report_idempotently(
        db: Session,
        report: ReconciliationReport,
        *,
        source_hash: str | None = None,
    ) -> tuple[int, bool]:
        if source_hash is not None:
            existing = (
                db.query(ReconciliationReportRecord)
                .filter(
                    ReconciliationReportRecord.biller_name == report.biller_name,
                    ReconciliationReportRecord.settlement_date
                    == report.settlement_date,
                    ReconciliationReportRecord.source_hash == source_hash,
                )
                .first()
            )
            if existing is not None:
                return existing.report_id, False

        record = ReconciliationReportRecord(
            biller_name=report.biller_name,
            settlement_date=report.settlement_date,
            total_entries=report.total_entries,
            matched_count=report.matched_count,
            mismatch_count=report.mismatch_count,
            unmatched_count=report.unmatched_count,
            source_hash=source_hash,
        )
        db.add(record)
        try:
            # Flush inside the guarded transaction: a concurrent duplicate can
            # violate the unique source index before commit, during this flush.
            db.flush()
            for item in report.discrepancies:
                db.add(
                    ReconciliationDiscrepancyRecord(
                        report_id=record.report_id,
                        payment_reference=item.payment_reference,
                        discrepancy_type=item.discrepancy_type,
                        paylink_status=item.paylink_status,
                        biller_status=item.biller_status,
                        paylink_amount=item.paylink_amount,
                        biller_amount=item.biller_amount,
                        note=item.note,
                    )
                )
            for item in report.resolution_candidates:
                db.add(
                    ReconciliationResolutionRecord(
                        report_id=record.report_id,
                        payment_reference=item.payment_reference,
                        target_status=item.target_status,
                        reason=item.reason,
                        requires_wallet_release=item.requires_wallet_release,
                    )
                )
            db.commit()
            return record.report_id, True
        except IntegrityError:
            db.rollback()
            if source_hash is None:
                raise
            existing = (
                db.query(ReconciliationReportRecord)
                .filter(
                    ReconciliationReportRecord.biller_name == report.biller_name,
                    ReconciliationReportRecord.settlement_date
                    == report.settlement_date,
                    ReconciliationReportRecord.source_hash == source_hash,
                )
                .first()
            )
            if existing is None:
                raise
            return existing.report_id, False

    @staticmethod
    def report_csv(report: ReconciliationReport) -> str:
        output = io.StringIO()
        writer = csv.writer(output)
        writer.writerow(
            [
                "discrepancy_type",
                "payment_reference",
                "paylink_status",
                "biller_status",
                "paylink_amount",
                "biller_amount",
                "note",
            ]
        )
        for item in report.discrepancies:
            writer.writerow(
                [
                    item.discrepancy_type,
                    item.payment_reference or "",
                    item.paylink_status or "",
                    item.biller_status or "",
                    str(item.paylink_amount or ""),
                    str(item.biller_amount or ""),
                    item.note,
                ]
            )
        return output.getvalue()
