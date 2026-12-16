from abc import ABC, abstractmethod
from dataclasses import dataclass
from datetime import datetime, time, timedelta, timezone
from decimal import Decimal
from zoneinfo import ZoneInfo

from sqlalchemy import func
from sqlalchemy.orm import Session

from app.models.accounts import User
from app.models.fraud import FraudAttempt
from app.models.payment import Payment
from app.payments.status import PaymentStatus

CAIRO_TIMEZONE = ZoneInfo("Africa/Cairo")

DAILY_LIMITS = {
    "Basic": Decimal("5000.00"),
    "Verified": Decimal("30000.00"),
}

MAX_ATTEMPTS = 5
VELOCITY_WINDOW_SECONDS = 60
BLOCK_DURATION_MINUTES = 10


@dataclass
class FraudContext:
    db: Session
    user_id: int
    amount: Decimal
    user: User | None = None


class FraudCheck(ABC):
    """Base handler for the Chain of Responsibility."""

    def __init__(self):
        self._next_handler = None

    def set_next(self, handler):
        self._next_handler = handler
        return handler

    def handle(self, context: FraudContext):
        self.check(context)

        if self._next_handler:
            return self._next_handler.handle(context)

        return context

    @abstractmethod
    def check(self, context: FraudContext) -> None:
        pass


class CustomerValidationCheck(FraudCheck):
    """Ensure the payment belongs to a valid customer."""

    def check(self, context: FraudContext) -> None:
        user = context.db.query(User).filter(User.user_id == context.user_id).first()

        if not user:
            raise ValueError("Customer not found")

        if user.role != "Customer":
            raise ValueError("Fraud checks must be applied to the customer")

        context.user = user


class VelocityCheck(FraudCheck):
    """Count payment attempts within a sliding 60-second window."""

    def check(self, context: FraudContext) -> None:
        now = utc_now_naive()
        window_start = now - timedelta(seconds=VELOCITY_WINDOW_SECONDS)

        db = context.db
        user_id = context.user_id

        active_block = (
            db.query(FraudAttempt)
            .filter(
                FraudAttempt.user_id == user_id,
                FraudAttempt.blocked_until.isnot(None),
                FraudAttempt.blocked_until > now,
            )
            .order_by(FraudAttempt.blocked_until.desc())
            .first()
        )

        if active_block:
            raise ValueError(
                "Payment attempts are temporarily blocked. "
                f"Try again after {active_block.blocked_until} UTC."
            )

        recent_attempts = (
            db.query(FraudAttempt)
            .filter(
                FraudAttempt.user_id == user_id,
                FraudAttempt.attempted_at >= window_start,
                FraudAttempt.attempted_at <= now,
            )
            .count()
        )

        attempt = FraudAttempt(
            user_id=user_id,
            attempted_at=now,
        )

        if recent_attempts >= MAX_ATTEMPTS:
            attempt.blocked_until = now + timedelta(minutes=BLOCK_DURATION_MINUTES)

            try:
                db.add(attempt)
                db.commit()
            except Exception:
                db.rollback()
                raise

            raise ValueError(
                "Too many payment attempts. Customer is blocked for 10 minutes."
            )

        try:
            db.add(attempt)
            db.commit()
        except Exception:
            db.rollback()
            raise


class DailyLimitCheck(FraudCheck):
    """Check the customer's completed payments for the current Cairo day."""

    def check(self, context: FraudContext) -> None:
        user = context.user

        if user is None:
            raise ValueError("Customer validation must run first")

        verification_level = user.verification_level or "Basic"
        daily_limit = DAILY_LIMITS.get(verification_level)

        if daily_limit is None:
            raise ValueError("Unsupported customer verification level")

        start_utc, end_utc = get_cairo_day_utc_range()

        completed_total = (
            context.db.query(func.coalesce(func.sum(Payment.amount), 0))
            .filter(
                Payment.user_id == user.user_id,
                Payment.status == PaymentStatus.COMPLETED.value,
                Payment.created_at >= start_utc,
                Payment.created_at < end_utc,
            )
            .scalar()
        )

        completed_total = Decimal(str(completed_total or 0))

        if completed_total + context.amount > daily_limit:
            remaining = max(
                daily_limit - completed_total,
                Decimal("0.00"),
            )

            raise ValueError(
                "Daily payment limit exceeded. "
                f"Daily limit: {daily_limit} EGP. "
                f"Remaining today: {remaining} EGP."
            )


def utc_now_naive() -> datetime:
    """Return current UTC time as a naive datetime for database storage."""
    return datetime.now(timezone.utc).replace(tzinfo=None)


def get_cairo_day_utc_range() -> tuple[datetime, datetime]:
    """Get the current Cairo calendar day as a UTC datetime range."""

    cairo_now = datetime.now(CAIRO_TIMEZONE)

    cairo_midnight = datetime.combine(
        cairo_now.date(),
        time.min,
        tzinfo=CAIRO_TIMEZONE,
    )

    next_cairo_midnight = cairo_midnight + timedelta(days=1)

    start_utc = cairo_midnight.astimezone(timezone.utc).replace(tzinfo=None)

    end_utc = next_cairo_midnight.astimezone(timezone.utc).replace(tzinfo=None)

    return start_utc, end_utc


def build_fraud_chain() -> FraudCheck:
    """Build and return the fraud checks chain."""

    customer_check = CustomerValidationCheck()
    velocity_check = VelocityCheck()
    daily_limit_check = DailyLimitCheck()

    customer_check.set_next(velocity_check).set_next(daily_limit_check)

    return customer_check


def check_fraud_rules(
    db: Session,
    user_id: int,
    amount: Decimal,
) -> None:
    """Execute all fraud checks through Chain of Responsibility."""

    context = FraudContext(
        db=db,
        user_id=user_id,
        amount=amount,
    )

    fraud_chain = build_fraud_chain()
    fraud_chain.handle(context)
