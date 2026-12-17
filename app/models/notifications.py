"""Persistence model for outbound customer notifications."""

from datetime import datetime, timezone

from sqlalchemy import Column, DateTime, Integer, String, Text, UniqueConstraint

from app.database import Base


class NotificationRecord(Base):
    __tablename__ = "notifications"
    __table_args__ = (
        UniqueConstraint(
            "event_key", "channel", name="uq_notifications_event_channel"
        ),
    )

    notification_id = Column(Integer, primary_key=True, index=True)
    payment_reference = Column(String(120), nullable=False, index=True)
    # Nullable for backward compatibility with notification rows created before
    # event idempotency was introduced.
    event_key = Column(String(64), nullable=True, index=True)
    recipient = Column(String(255), nullable=False)
    channel = Column(String(20), nullable=False)
    message = Column(Text, nullable=False)
    status = Column(String(20), nullable=False, default="Pending", index=True)
    retry_count = Column(Integer, nullable=False, default=0)
    max_retries = Column(Integer, nullable=False, default=3)
    last_error = Column(Text, nullable=True)
    created_at = Column(
        DateTime, nullable=False, default=lambda: datetime.now(timezone.utc)
    )
    sent_at = Column(DateTime, nullable=True)
