"""Account and wallet persistence models.

Balances are derived from LedgerEntry rows. Do not update a balance column:
this keeps the ledger as the financial source of truth (US-05).
"""

from datetime import datetime, timezone

from sqlalchemy import (
    CheckConstraint,
    Column,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    UniqueConstraint,
)
from sqlalchemy.orm import relationship

from app.database import Base


class User(Base):
    __tablename__ = "users"

    user_id = Column(Integer, primary_key=True, index=True)
    name = Column(String(120), nullable=False)
    email = Column(String(255), nullable=False, unique=True, index=True)
    phone = Column(String(30), nullable=False, unique=True, index=True)
    role = Column(String(30), nullable=False, default="Customer")
    verification_level = Column(String(20), nullable=False, default="Basic")
    status = Column(String(20), nullable=False, default="Active")
    registered_at = Column(
        DateTime, nullable=False, default=lambda: datetime.now(timezone.utc)
    )

    wallet = relationship(
        "Wallet", back_populates="user", uselist=False, cascade="all, delete-orphan"
    )


class Wallet(Base):
    __tablename__ = "wallets"
    __table_args__ = (UniqueConstraint("user_id", name="uq_wallet_user"),)

    wallet_id = Column(Integer, primary_key=True, index=True)
    user_id = Column(
        Integer,
        ForeignKey("users.user_id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    user = relationship("User", back_populates="wallet")
    ledger_entries = relationship(
        "LedgerEntry", back_populates="wallet", cascade="all, delete-orphan"
    )
    topups = relationship(
        "TopUp", back_populates="wallet", cascade="all, delete-orphan"
    )


class LedgerEntry(Base):
    __tablename__ = "ledger_entries"
    __table_args__ = (
        CheckConstraint("amount >= 0", name="ck_ledger_amount_nonnegative"),
    )

    ledger_entry_id = Column(Integer, primary_key=True, index=True)
    wallet_id = Column(
        Integer,
        ForeignKey("wallets.wallet_id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    entry_type = Column(
        String(20), nullable=False
    )  # TopUp, Hold, Release, Charge, Refund, Commission
    bucket = Column(String(20), nullable=False)  # available or held
    direction = Column(String(10), nullable=False)  # credit or debit
    amount = Column(Numeric(12, 2), nullable=False)
    reason = Column(String(255), nullable=False)
    reference = Column(String(100), nullable=True, index=True)
    created_at = Column(
        DateTime, nullable=False, default=lambda: datetime.now(timezone.utc), index=True
    )

    wallet = relationship("Wallet", back_populates="ledger_entries")


Index(
    "uq_ledger_commission_reference",
    LedgerEntry.wallet_id,
    LedgerEntry.reference,
    unique=True,
    sqlite_where=(
        (LedgerEntry.entry_type == "Commission") & (LedgerEntry.reference.isnot(None))
    ),
)


class TopUp(Base):
    __tablename__ = "topups"

    topup_id = Column(Integer, primary_key=True, index=True)
    wallet_id = Column(
        Integer,
        ForeignKey("wallets.wallet_id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    amount = Column(Numeric(12, 2), nullable=False)
    method = Column(String(30), nullable=False)  # SimulatedCard or AgentCash
    status = Column(String(20), nullable=False, default="Pending")
    created_at = Column(
        DateTime, nullable=False, default=lambda: datetime.now(timezone.utc)
    )
    completed_at = Column(DateTime, nullable=True)

    wallet = relationship("Wallet", back_populates="topups")
