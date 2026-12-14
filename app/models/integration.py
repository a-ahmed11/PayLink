"""Persistence models for biller callbacks."""

from datetime import datetime, timezone

from sqlalchemy import Column, DateTime, Integer, String, Text, UniqueConstraint

from app.database import Base


class BillerCallbackRecord(Base):
    __tablename__ = "biller_callbacks"
    __table_args__ = (
        UniqueConstraint("biller_name", "callback_id", name="uq_biller_callback_id"),
    )

    callback_record_id = Column(Integer, primary_key=True, index=True)
    biller_name = Column(String(80), nullable=False, index=True)
    callback_id = Column(String(120), nullable=False)
    payment_reference = Column(String(120), nullable=False, index=True)
    outcome = Column(String(20), nullable=False)
    payload_json = Column(Text, nullable=False)
    duplicate_count = Column(Integer, nullable=False, default=0)
    ignored_reason = Column(String(120), nullable=True)
    received_at = Column(
        DateTime, nullable=False, default=lambda: datetime.now(timezone.utc)
    )
    last_duplicate_at = Column(DateTime, nullable=True)
