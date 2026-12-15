from datetime import datetime, timezone

from sqlalchemy import Column, DateTime, ForeignKey, Integer, String
from sqlalchemy.orm import relationship

from app.database import Base


class PaymentStatusHistory(Base):
    __tablename__ = "payment_status_history"

    history_id = Column(Integer, primary_key=True, index=True)

    payment_id = Column(Integer, ForeignKey("payments.payment_id"), nullable=False)
    old_status = Column(String(20), nullable=True)
    new_status = Column(String(20), nullable=False)

    changed_at = Column(
        DateTime, default=lambda: datetime.now(timezone.utc), nullable=False
    )
    reason = Column(String(255), nullable=False)

    payment = relationship("Payment", back_populates="status_history")
