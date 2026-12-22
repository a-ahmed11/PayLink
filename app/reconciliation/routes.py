"""HTTP endpoint for uploading and running a biller settlement CSV."""

import hashlib
from datetime import date, datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel
from sqlalchemy import and_, or_
from sqlalchemy.orm import Session

from app.database import get_db
from app.events.bus import event_bus
from app.models.catalog import Biller, BillerService
from app.models.payment import Payment
from app.models.reconciliation import (
    ReconciliationDiscrepancyRecord,
    ReconciliationReportRecord,
    ReconciliationResolutionRecord,
)
from app.reconciliation.service import ReconciliationService, SettlementFileError

router = APIRouter(tags=["Reconciliation"])
reconciliation_service = ReconciliationService()
SYSTEM_TIMEZONE = ZoneInfo("Africa/Cairo")


class ApplyResolutionRequest(BaseModel):
    confirmed: bool


def _settlement_window_utc(settlement_date: date) -> tuple[datetime, datetime]:
    """Return the Cairo business-day window as naive UTC DB timestamps.

    Payment.created_at is stored as a timezone-naive UTC DateTime in the current
    SQLite schema. Build the local business-day boundaries first so timezone/DST
    rules are applied before converting them to the same UTC storage convention.
    """
    local_start = datetime.combine(settlement_date, time.min, tzinfo=SYSTEM_TIMEZONE)
    local_end = local_start + timedelta(days=1)
    return (
        local_start.astimezone(timezone.utc).replace(tzinfo=None),
        local_end.astimezone(timezone.utc).replace(tzinfo=None),
    )


def _payments_for_settlement(
    db: Session,
    *,
    biller_id: int,
    settlement_date: date,
    settlement_references: set[str],
) -> list[Payment]:
    """Load today's payments plus older Unknown or explicitly listed payments.

    Completed/Failed payments from previous days must not be reported missing
    from today's file. Older Unknown payments remain eligible for resolution,
    and references present in the settlement file are loaded even when late.
    """
    start_utc, end_utc = _settlement_window_utc(settlement_date)
    payment_ids = {
        int(reference) for reference in settlement_references if reference.isdigit()
    }
    query = (
        db.query(Payment)
        .join(BillerService, Payment.service_id == BillerService.service_id)
        .filter(BillerService.biller_id == biller_id)
    )
    relevant_payment = or_(
        and_(Payment.created_at >= start_utc, Payment.created_at < end_utc),
        Payment.status == "Unknown",
        Payment.payment_id.in_(payment_ids),
    )
    return query.filter(relevant_payment).all()


def _report_event_envelope(report, report_id: int) -> dict[str, object]:
    """Build the stable common event metadata for a committed report."""
    return {
        "event_type": "reconciliation.report.created",
        "event_id": f"reconciliation-report:{report_id}",
        "occurred_at": datetime.now(timezone.utc).isoformat(),
        "report_id": report_id,
        "biller_name": report.biller_name,
        "settlement_date": report.settlement_date.isoformat(),
        "total_entries": report.total_entries,
        "matched_count": report.matched_count,
        "mismatch_count": report.mismatch_count,
        "unmatched_count": report.unmatched_count,
    }


def _stored_report_payload(db: Session, report_id: int) -> dict[str, object]:
    report = db.get(ReconciliationReportRecord, report_id)
    if report is None:
        raise HTTPException(status_code=404, detail="Reconciliation report not found")
    discrepancies = (
        db.query(ReconciliationDiscrepancyRecord)
        .filter(ReconciliationDiscrepancyRecord.report_id == report_id)
        .order_by(ReconciliationDiscrepancyRecord.discrepancy_id)
        .all()
    )
    resolutions = (
        db.query(ReconciliationResolutionRecord)
        .filter(ReconciliationResolutionRecord.report_id == report_id)
        .order_by(ReconciliationResolutionRecord.resolution_id)
        .all()
    )
    return {
        "report_id": report.report_id,
        "biller_name": report.biller_name,
        "settlement_date": report.settlement_date.isoformat(),
        "total_entries": report.total_entries,
        "matched_count": report.matched_count,
        "mismatch_count": report.mismatch_count,
        "unmatched_count": report.unmatched_count,
        "discrepancies": [
            {
                "discrepancy_id": item.discrepancy_id,
                "payment_reference": item.payment_reference,
                "discrepancy_type": item.discrepancy_type,
                "paylink_status": item.paylink_status,
                "biller_status": item.biller_status,
                "paylink_amount": str(item.paylink_amount)
                if item.paylink_amount is not None
                else None,
                "biller_amount": str(item.biller_amount)
                if item.biller_amount is not None
                else None,
                "note": item.note,
                "reviewed": bool(item.reviewed),
            }
            for item in discrepancies
        ],
        "resolution_candidates": [
            {
                "resolution_id": item.resolution_id,
                "payment_reference": item.payment_reference,
                "target_status": item.target_status,
                "reason": item.reason,
                "requires_wallet_release": bool(item.requires_wallet_release),
                "applied": bool(item.applied),
            }
            for item in resolutions
        ],
    }


@router.post("/{biller_name}")
async def reconcile_settlement_file(
    biller_name: str,
    request: Request,
    settlement_date: date,
    db: Session = Depends(get_db),
):
    """Accept a CSV body and persist a report; no payment state is changed here."""
    try:
        csv_text = (await request.body()).decode("utf-8-sig")
        entries = reconciliation_service.parse_csv(csv_text)
    except (UnicodeDecodeError, SettlementFileError) as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    biller = (
        db.query(Biller)
        .filter(Biller.name.ilike(biller_name), Biller.is_active.is_(True))
        .first()
    )
    if biller is None:
        raise HTTPException(status_code=404, detail="Active biller not found")
    payments = _payments_for_settlement(
        db,
        biller_id=biller.biller_id,
        settlement_date=settlement_date,
        settlement_references={entry.payment_reference for entry in entries},
    )
    snapshots = [reconciliation_service.payment_snapshot(item) for item in payments]
    report = reconciliation_service.reconcile(
        biller_name=biller.name,
        settlement_date=settlement_date,
        payments=snapshots,
        settlement_entries=entries,
    )
    source_hash = hashlib.sha256(csv_text.encode("utf-8")).hexdigest()
    report_id, created = reconciliation_service.persist_report_idempotently(
        db, report, source_hash=source_hash
    )
    if not created:
        payload = _stored_report_payload(db, report_id)
        payload["duplicate_upload"] = True
        return payload

    payload = report.as_dict()
    payload["report_id"] = report_id
    payload["duplicate_upload"] = False

    event_envelope = _report_event_envelope(report, report_id)
    await event_bus.publish("reconciliation.report.created", event_envelope)

    if report.discrepancies:
        await event_bus.publish(
            "reconciliation.mismatch.detected",
            {
                **event_envelope,
                "event_type": "reconciliation.mismatch.detected",
                "event_id": f"reconciliation-mismatch:{report_id}",
                "discrepancies": [item.as_dict() for item in report.discrepancies],
            },
        )
    return payload


@router.get("/reports/{report_id}")
def get_reconciliation_report(report_id: int, db: Session = Depends(get_db)):
    return _stored_report_payload(db, report_id)


@router.post("/reports/{report_id}/resolutions/{resolution_id}/apply")
async def apply_reconciliation_resolution(
    report_id: int,
    resolution_id: int,
    request: ApplyResolutionRequest,
    db: Session = Depends(get_db),
):
    """Apply a reviewed Unknown-payment candidate through Payment Processing.

    The financial state transition and wallet operation are delegated to the
    existing Payment Processing recovery handler; Reconciliation only marks the
    candidate applied after that handler confirms completion.
    """
    if not request.confirmed:
        raise HTTPException(
            status_code=400,
            detail="Explicit confirmation is required to apply a resolution",
        )

    report = db.get(ReconciliationReportRecord, report_id)
    if report is None:
        raise HTTPException(status_code=404, detail="Reconciliation report not found")

    resolution = db.get(ReconciliationResolutionRecord, resolution_id)
    if resolution is None or resolution.report_id != report_id:
        raise HTTPException(status_code=404, detail="Resolution candidate not found")
    if resolution.applied:
        return {
            "report_id": report_id,
            "resolution_id": resolution_id,
            "applied": True,
            "duplicate": True,
        }
    if resolution.target_status not in {"Completed", "Failed"}:
        raise HTTPException(
            status_code=422, detail="Unsupported resolution target status"
        )

    if not resolution.payment_reference.isdigit():
        raise HTTPException(
            status_code=422,
            detail="Payment reference is not a numeric PayLink ID",
        )
    payment = db.get(Payment, int(resolution.payment_reference))
    if payment is None:
        raise HTTPException(
            status_code=404, detail="Payment for resolution was not found"
        )

    # A recovery worker may have completed the same Unknown payment already.
    already_reflected = (
        resolution.target_status == "Completed" and payment.status == "Completed"
    ) or (resolution.target_status == "Failed" and payment.status == "Refunded")
    if already_reflected:
        resolution.applied = True
        db.commit()
        return {
            "report_id": report_id,
            "resolution_id": resolution_id,
            "payment_reference": resolution.payment_reference,
            "payment_status": payment.status,
            "applied": True,
            "already_reflected": True,
        }

    if payment.status != "Unknown":
        raise HTTPException(
            status_code=409,
            detail=(
                f"Resolution requires an Unknown payment; current status is {payment.status}. "
                "No wallet or payment change was made."
            ),
        )

    # This is the same handler used by the Unknown-payment retry worker, so
    # capture/release, status history, agent commission and events stay aligned
    # with Payment Processing's existing behavior.
    from app.payments.retry_worker import _apply_result

    biller_outcome = "SUCCESS" if resolution.target_status == "Completed" else "FAILED"
    try:
        outcome = await _apply_result(db, payment, biller_outcome, resolution.reason)
    except Exception as exc:
        db.rollback()
        raise HTTPException(
            status_code=409, detail=f"Payment resolution could not be applied: {exc}"
        ) from exc

    db.refresh(payment)
    expected_status = (
        "Completed" if resolution.target_status == "Completed" else "Refunded"
    )
    if outcome not in {"SUCCESS", "FAILED"} or payment.status != expected_status:
        raise HTTPException(
            status_code=409,
            detail="Payment Processing did not complete the requested resolution",
        )

    resolution.applied = True
    db.commit()
    return {
        "report_id": report_id,
        "resolution_id": resolution_id,
        "payment_reference": resolution.payment_reference,
        "payment_status": payment.status,
        "applied": True,
        "outcome": outcome,
    }
