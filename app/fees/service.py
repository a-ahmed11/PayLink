from datetime import datetime
from decimal import ROUND_HALF_UP, Decimal
from enum import Enum

from sqlalchemy.orm import Session

from app.models.catalog import BillerPromotion

CENT = Decimal("0.01")


class ServiceType(str, Enum):
    electricity = "electricity"
    water = "water"
    mobile = "mobile"
    internet = "internet"


def _to_system_datetime(value: datetime) -> datetime:
    """Convert timezone-aware datetimes to the system's local time."""
    if value.tzinfo is not None:
        return value.astimezone().replace(tzinfo=None)

    return value


def validate_promotion_period(
    db: Session,
    biller_id: int,
    start_at: datetime,
    end_at: datetime,
    exclude_promotion_id: int | None = None,
) -> None:
    """Validate a promotion period and prevent overlapping promotions."""
    start_at = _to_system_datetime(start_at)
    end_at = _to_system_datetime(end_at)

    if start_at >= end_at:
        raise ValueError("Promotion start_at must be earlier than end_at")

    query = db.query(BillerPromotion).filter(
        BillerPromotion.biller_id == biller_id,
        BillerPromotion.start_at < end_at,
        BillerPromotion.end_at > start_at,
    )

    if exclude_promotion_id is not None:
        query = query.filter(BillerPromotion.promotion_id != exclude_promotion_id)

    if query.first() is not None:
        raise ValueError(
            "Promotion period overlaps with another promotion for this biller"
        )


def has_active_promotion(
    db: Session,
    biller_id: int,
    now: datetime | None = None,
) -> bool:
    """Check whether the biller has an active promotion right now."""
    current_time = _to_system_datetime(now or datetime.now())

    return (
        db.query(BillerPromotion)
        .filter(
            BillerPromotion.biller_id == biller_id,
            BillerPromotion.is_active.is_(True),
            BillerPromotion.start_at <= current_time,
            BillerPromotion.end_at >= current_time,
        )
        .first()
        is not None
    )


def calculate_fee(
    amount: Decimal,
    service_type: str,
    db: Session | None = None,
    biller_id: int | None = None,
    now: datetime | None = None,
) -> Decimal:
    """Calculate the service fee, applying an active promotion if available."""
    amount = Decimal(str(amount))

    if not amount.is_finite() or amount < 0:
        raise ValueError("Amount must be a finite non-negative number")

    normalized_type = service_type.strip().lower()

    if normalized_type in ("electricity", "water"):
        fee = Decimal("2.50")

    elif normalized_type == "mobile":
        fee = max(
            amount * Decimal("0.015"),
            Decimal("1.00"),
        )

    elif normalized_type == "internet":
        fee = Decimal("2.00") if amount <= Decimal("200") else Decimal("4.00")

    else:
        raise ValueError("Unsupported service type")

    # An active promotion makes the service fee zero.
    if db is not None and biller_id is not None:
        if has_active_promotion(db, biller_id, now):
            return Decimal("0.00")

    return fee.quantize(CENT, rounding=ROUND_HALF_UP)
