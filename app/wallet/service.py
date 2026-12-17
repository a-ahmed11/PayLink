from datetime import datetime, timezone
from decimal import Decimal
from uuid import uuid4

from fastapi import HTTPException
from sqlalchemy import case, func, update
from sqlalchemy.orm import Session

from app.accounts.service import ensure_customer_active
from app.models.accounts import LedgerEntry, TopUp, User, Wallet

CENT = Decimal("0.01")
SUPPORTED_METHODS = {"SimulatedCard", "AgentCash"}


def _commit_or_rollback(db: Session):
    """Save the whole wallet operation, or undo it if saving fails."""
    try:
        db.commit()
    except Exception:
        db.rollback()
        raise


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
    ensure_customer_active(db, user_id)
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
    _commit_or_rollback(db)
    db.refresh(topup)
    return topup


def _validate_funds_request(amount: Decimal, reference: str):
    if amount <= 0:
        raise HTTPException(status_code=422, detail="Amount must be positive")
    if not reference or not reference.strip():
        raise HTTPException(status_code=422, detail="Payment reference is required")


def _wallet_for_id(db: Session, wallet_id: int):
    wallet = db.query(Wallet).filter(Wallet.wallet_id == wallet_id).first()
    if not wallet:
        raise HTTPException(status_code=404, detail="Wallet not found")
    return wallet


def _payment_entries(db: Session, wallet_id: int, reference: str):
    return (
        db.query(LedgerEntry)
        .filter(
            LedgerEntry.wallet_id == wallet_id,
            LedgerEntry.reference == reference,
        )
        .all()
    )


def _held_amount_for_reference(entries):
    amount = Decimal("0.00")
    for entry in entries:
        if entry.bucket == "held":
            if entry.direction == "credit":
                amount += Decimal(str(entry.amount))
            else:
                amount -= Decimal(str(entry.amount))
    return amount.quantize(CENT)


def _lock_wallet_for_update(db: Session, wallet_id: int):
    """Serialize wallet writes before reading ledger balances.

    Row locks protect databases that support them. SQLite ignores FOR UPDATE,
    so a no-op UPDATE obtains its database write lock before the balance check.
    """
    db.execute(
        update(Wallet)
        .where(Wallet.wallet_id == wallet_id)
        .values(user_id=Wallet.user_id)
        .execution_options(synchronize_session=False)
    )
    wallet = _wallet_for_id(db, wallet_id)
    return wallet


def hold_funds(db: Session, wallet_id: int, amount: Decimal, reference: str):
    """Move funds from available to held for a payment."""
    _validate_funds_request(amount, reference)
    wallet = _lock_wallet_for_update(db, wallet_id)
    ensure_customer_active(db, wallet.user_id)
    entries = _payment_entries(db, wallet_id, reference)
    if entries:
        raise HTTPException(
            status_code=409, detail="Payment reference has already been used"
        )

    totals = balances(db, wallet.wallet_id)
    if totals["available"] < amount:
        raise HTTPException(status_code=400, detail="Insufficient available balance")

    db.add_all(
        [
            LedgerEntry(
                wallet_id=wallet.wallet_id,
                entry_type="Hold",
                bucket="available",
                direction="debit",
                amount=amount,
                reason="Funds held for payment",
                reference=reference,
            ),
            LedgerEntry(
                wallet_id=wallet.wallet_id,
                entry_type="Hold",
                bucket="held",
                direction="credit",
                amount=amount,
                reason="Funds held for payment",
                reference=reference,
            ),
        ]
    )
    _commit_or_rollback(db)
    return balances(db, wallet.wallet_id)


def capture_funds(db: Session, wallet_id: int, amount: Decimal, reference: str):
    """Consume previously held funds after a payment succeeds."""
    _validate_funds_request(amount, reference)
    wallet = _lock_wallet_for_update(db, wallet_id)
    entries = _payment_entries(db, wallet_id, reference)
    if not any(entry.entry_type == "Hold" for entry in entries):
        raise HTTPException(
            status_code=409, detail="No held funds found for this payment"
        )
    captured = [entry for entry in entries if entry.entry_type == "Capture"]
    released = [entry for entry in entries if entry.entry_type == "Release"]
    if captured:
        captured_amount = sum(
            (Decimal(str(entry.amount)) for entry in captured), Decimal("0.00")
        )
        if captured_amount == amount:
            db.rollback()
            return balances(db, wallet.wallet_id)
        raise HTTPException(
            status_code=409,
            detail="Payment was captured with a different amount",
        )
    if released:
        raise HTTPException(status_code=409, detail="Payment was already released")
    if _held_amount_for_reference(entries) < amount:
        raise HTTPException(
            status_code=400, detail="Insufficient held balance for this payment"
        )

    db.add(
        LedgerEntry(
            wallet_id=wallet.wallet_id,
            entry_type="Capture",
            bucket="held",
            direction="debit",
            amount=amount,
            reason="Held funds captured after successful payment",
            reference=reference,
        )
    )
    _commit_or_rollback(db)
    return balances(db, wallet.wallet_id)


def release_funds(db: Session, wallet_id: int, amount: Decimal, reference: str):
    """Return previously held funds to available after a payment fails."""
    _validate_funds_request(amount, reference)
    wallet = _lock_wallet_for_update(db, wallet_id)
    entries = _payment_entries(db, wallet_id, reference)
    if not any(entry.entry_type == "Hold" for entry in entries):
        raise HTTPException(
            status_code=409, detail="No held funds found for this payment"
        )
    released = [entry for entry in entries if entry.entry_type == "Release"]
    captured = [entry for entry in entries if entry.entry_type == "Capture"]
    if released:
        released_amount = sum(
            (
                Decimal(str(entry.amount))
                for entry in released
                if entry.bucket == "held" and entry.direction == "debit"
            ),
            Decimal("0.00"),
        )
        if released_amount == amount:
            db.rollback()
            return balances(db, wallet.wallet_id)
        raise HTTPException(
            status_code=409,
            detail="Payment was released with a different amount",
        )
    if captured:
        raise HTTPException(status_code=409, detail="Payment was already captured")
    if _held_amount_for_reference(entries) < amount:
        raise HTTPException(
            status_code=400, detail="Insufficient held balance for this payment"
        )

    db.add_all(
        [
            LedgerEntry(
                wallet_id=wallet.wallet_id,
                entry_type="Release",
                bucket="held",
                direction="debit",
                amount=amount,
                reason="Held funds released after failed payment",
                reference=reference,
            ),
            LedgerEntry(
                wallet_id=wallet.wallet_id,
                entry_type="Release",
                bucket="available",
                direction="credit",
                amount=amount,
                reason="Held funds returned after failed payment",
                reference=reference,
            ),
        ]
    )
    _commit_or_rollback(db)
    return balances(db, wallet.wallet_id)
