from datetime import datetime, timezone
from decimal import Decimal
from uuid import uuid4

from fastapi import HTTPException
from sqlalchemy import case, func
from sqlalchemy.orm import Session

from app.models.accounts import LedgerEntry, TopUp, User, Wallet

CENT = Decimal("0.01")
SUPPORTED_METHODS = {"SimulatedCard", "AgentCash"}


def wallet_for_user(db: Session, user_id: int):
    wallet = db.query(Wallet).filter(Wallet.user_id == user_id).first()
    if not wallet:
        if not db.query(User).filter(User.user_id == user_id).first():
            raise HTTPException(status_code=404, detail="Customer not found")
        raise HTTPException(status_code=404, detail="Wallet not found")
    return wallet


def balances(db: Session, wallet_id: int):
    # Signed ledger arithmetic; balances are never stored as mutable columns.
    rows = (
        db.query(
            LedgerEntry.bucket,
            func.coalesce(
                func.sum(
                    case(
                        (LedgerEntry.direction == "credit", LedgerEntry.amount),
                        else_=-LedgerEntry.amount,
                    )
                ),
                0,
            ),
        )
        .filter(LedgerEntry.wallet_id == wallet_id)
        .group_by(LedgerEntry.bucket)
        .all()
    )
    result = {"available": Decimal("0.00"), "held": Decimal("0.00")}
    for bucket, amount in rows:
        result[bucket] = Decimal(str(amount)).quantize(CENT)
    return result


def wallet_details(db: Session, user_id: int):
    wallet = wallet_for_user(db, user_id)
    totals = balances(db, wallet.wallet_id)
    history = (
        db.query(LedgerEntry)
        .filter(LedgerEntry.wallet_id == wallet.wallet_id)
        .order_by(LedgerEntry.created_at.desc(), LedgerEntry.ledger_entry_id.desc())
        .limit(100)
        .all()
    )
    return {
        "wallet_id": wallet.wallet_id,
        "user_id": user_id,
        "available_balance": totals["available"],
        "held_balance": totals["held"],
        "history": history,
    }


def top_up(
    db: Session,
    user_id: int,
    amount: Decimal,
    method: str,
    simulate_success: bool = True,
):
    if method not in SUPPORTED_METHODS:
        raise HTTPException(
            status_code=422,
            detail=f"method must be one of {sorted(SUPPORTED_METHODS)}",
        )
    wallet = wallet_for_user(db, user_id)
    if amount <= 0:
        raise HTTPException(status_code=422, detail="Amount must be positive")
    reference = f"TOPUP-{uuid4().hex}"
    topup = TopUp(
        wallet_id=wallet.wallet_id,
        amount=amount,
        method=method,
        status="Completed" if simulate_success else "Failed",
        completed_at=datetime.now(timezone.utc),
    )
    db.add(topup)
    db.flush()
    if simulate_success:
        db.add(
            LedgerEntry(
                wallet_id=wallet.wallet_id,
                entry_type="TopUp",
                bucket="available",
                direction="credit",
                amount=amount,
                reason=f"Wallet top-up via {method}",
                reference=reference,
            )
        )
    db.commit()
    db.refresh(topup)
    return topup
