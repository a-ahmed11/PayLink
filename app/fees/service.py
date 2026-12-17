from abc import ABC, abstractmethod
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


# Strategy Pattern


class FeeStrategy(ABC):
    """Common interface for all fee calculation strategies."""

    @abstractmethod
    def calculate(self, amount: Decimal) -> Decimal:
        pass


class FixedFeeStrategy(FeeStrategy):
    """Calculate a fixed fee regardless of the payment amount."""

    def __init__(self, fee: Decimal):
        self.fee = fee

    def calculate(self, amount: Decimal) -> Decimal:
        return self.fee


class PercentageFeeStrategy(FeeStrategy):
    """Calculate a percentage-based fee with a minimum fee."""

    def __init__(self, percentage: Decimal, minimum_fee: Decimal):
        self.percentage = percentage
        self.minimum_fee = minimum_fee

    def calculate(self, amount: Decimal) -> Decimal:
        return max(
            amount * self.percentage / Decimal("100"),
            self.minimum_fee,
        )


class TieredFeeStrategy(FeeStrategy):
    """Choose a fee based on the payment amount."""

    def __init__(
        self,
        threshold: Decimal,
        lower_fee: Decimal,
        upper_fee: Decimal,
    ):
        self.threshold = threshold
        self.lower_fee = lower_fee
        self.upper_fee = upper_fee

    def calculate(self, amount: Decimal) -> Decimal:
        if amount <= self.threshold:
            return self.lower_fee

        return self.upper_fee


# Each service type selects its own strategy.
FEE_STRATEGIES: dict[ServiceType, FeeStrategy] = {
    ServiceType.electricity: FixedFeeStrategy(Decimal("2.50")),
    ServiceType.water: FixedFeeStrategy(Decimal("2.50")),
    ServiceType.mobile: PercentageFeeStrategy(
        percentage=Decimal("1.5"),
        minimum_fee=Decimal("1.00"),
    ),
    ServiceType.internet: TieredFeeStrategy(
        threshold=Decimal("200"),
        lower_fee=Decimal("2.00"),
        upper_fee=Decimal("4.00"),
    ),
}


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
    """Calculate the service fee using the selected Fee Strategy."""
    amount = Decimal(str(amount))

    if not amount.is_finite() or amount < 0:
        raise ValueError("Amount must be a finite non-negative number")

    normalized_type = service_type.strip().lower()

    try:
        service = ServiceType(normalized_type)
    except ValueError as exc:
        raise ValueError("Unsupported service type") from exc

    strategy = FEE_STRATEGIES[service]
    fee = strategy.calculate(amount)

    # An active promotion makes the service fee zero.
    if db is not None and biller_id is not None:
        if has_active_promotion(db, biller_id, now):
            return Decimal("0.00")

    return fee.quantize(CENT, rounding=ROUND_HALF_UP)
