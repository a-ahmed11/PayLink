"""Typed data structures used by the reconciliation service."""

from dataclasses import asdict, dataclass
from datetime import date
from decimal import Decimal
from typing import Any


@dataclass(frozen=True)
class PaymentSnapshot:
    payment_reference: str
    amount: Decimal
    status: str


@dataclass(frozen=True)
class SettlementEntry:
    payment_reference: str
    amount: Decimal
    status: str
    biller_reference: str | None = None


@dataclass(frozen=True)
class Discrepancy:
    discrepancy_type: str
    payment_reference: str | None
    paylink_status: str | None
    biller_status: str | None
    paylink_amount: Decimal | None
    biller_amount: Decimal | None
    note: str

    def as_dict(self) -> dict[str, Any]:
        result = asdict(self)
        for key in ("paylink_amount", "biller_amount"):
            if result[key] is not None:
                result[key] = format(result[key], ".2f")
        return result


@dataclass(frozen=True)
class ResolutionCandidate:
    payment_reference: str
    target_status: str
    reason: str
    requires_wallet_release: bool = False


@dataclass(frozen=True)
class ReconciliationReport:
    biller_name: str
    settlement_date: date
    total_entries: int
    matched_count: int
    mismatch_count: int
    unmatched_count: int
    discrepancies: tuple[Discrepancy, ...]
    resolution_candidates: tuple[ResolutionCandidate, ...]

    def as_dict(self) -> dict[str, Any]:
        return {
            "biller_name": self.biller_name,
            "settlement_date": self.settlement_date.isoformat(),
            "total_entries": self.total_entries,
            "matched_count": self.matched_count,
            "mismatch_count": self.mismatch_count,
            "unmatched_count": self.unmatched_count,
            "discrepancies": [item.as_dict() for item in self.discrepancies],
            "resolution_candidates": [
                asdict(item) for item in self.resolution_candidates
            ],
        }
