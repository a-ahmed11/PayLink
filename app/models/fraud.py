from datetime import datetime, timezone

from sqlalchemy import Column, DateTime, ForeignKey, Index, Integer

from app.database import Base


def utc_now_naive():
    """Return current UTC time as a naive datetime for database storage."""
    return datetime.now(timezone.utc).replace(tzinfo=None)


class FraudAttempt(Base):
    __tablename__ = "fraud_attempts"

    __table_args__ = (
        Index("ix_fraud_attempts_user_attempted", "user_id", "attempted_at"),
    )

    attempt_id = Column(Integer, primary_key=True, index=True)

    user_id = Column(
        Integer,
        ForeignKey("users.user_id"),
        nullable=False,
        index=True,
    )

    attempted_at = Column(
        DateTime,
        nullable=False,
        default=utc_now_naive,
    )

    blocked_until = Column(DateTime, nullable=True)
