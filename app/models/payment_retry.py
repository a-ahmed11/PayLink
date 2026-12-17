"""Persistent records for Unknown payment status-query attempts."""

from datetime import datetime, timezone

from sqlalchemy import Column, DateTime, ForeignKey, Integer, String, UniqueConstraint

from app.database import Base


class PaymentRetryAttempt(Base):
    __tablename__ = "payment_retry_attempts"

    __table_args__ = (
        UniqueConstraint(
            "payment_id",
            "attempt_number",
            name="uq_payment_retry_attempt",
        ),
    )

    retry_attempt_id = Column(Integer, primary_key=True, index=True)
    payment_id = Column(
        Integer,
        ForeignKey("payments.payment_id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    attempt_number = Column(Integer, nullable=False)
    scheduled_at = Column(DateTime, nullable=False)
    started_at = Column(
        DateTime,
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
    )
    completed_at = Column(DateTime, nullable=True)
    outcome = Column(String(30), nullable=False, default="STARTED")
    error = Column(String(500), nullable=True)
