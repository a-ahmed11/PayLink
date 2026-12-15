from datetime import datetime, timezone

from sqlalchemy import Column, DateTime, ForeignKey, Integer, Numeric, String

from app.database import Base


class Payment(Base):
    __tablename__ = "payments"

    payment_id = Column(Integer, primary_key=True, index=True)

    user_id = Column(
        Integer,
        ForeignKey("users.user_id"),
        nullable=False
    )

    wallet_id = Column(
        Integer,
        ForeignKey("wallets.wallet_id"),
        nullable=False
    )

    service_id = Column(
        Integer,
        ForeignKey("services.service_id"),
        nullable=False
    )

    amount = Column(Numeric(12, 2), nullable=False)
    fee = Column(Numeric(12, 2), nullable=False, default=0)
    total_amount = Column(Numeric(12, 2), nullable=False)

    status = Column(String(20), nullable=False, default="Initiated")

    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc), nullable=False)
