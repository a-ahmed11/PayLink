from fastapi import HTTPException
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models.accounts import User, Wallet


def register_customer(db: Session, data):
    if (
        db.query(User)
        .filter((User.email == data.email) | (User.phone == data.phone))
        .first()
    ):
        raise HTTPException(
            status_code=409, detail="Email or phone is already registered"
        )

    user = User(
        name=data.name.strip(),
        email=str(data.email).lower(),
        phone=data.phone.strip(),
        role=data.role,
    )

    # Every registered user gets an initially empty wallet.
    user.wallet = Wallet()

    db.add(user)

    try:
        db.commit()
        db.refresh(user)

    except IntegrityError as err:
        db.rollback()
        raise HTTPException(
            status_code=409, detail="Email or phone is already registered"
        ) from err

    return user


def ensure_customer_active(db: Session, user_id: int):
    """Reject new financial operations for customers whose account is blocked."""
    user = db.query(User).filter(User.user_id == user_id).first()
    if not user:
        raise HTTPException(status_code=404, detail="Customer not found")
    if user.status != "Active":
        raise HTTPException(status_code=403, detail="Customer account is blocked")
    return user


def decide_verification(db: Session, user_id: int, approved: bool):
    """Upgrade a Basic customer when approved; rejection keeps the current level.

    A rejected upgrade request must not reset an already Verified customer to Basic.
    """
    user = db.query(User).filter(User.user_id == user_id).with_for_update().first()
    if not user:
        raise HTTPException(status_code=404, detail="Customer not found")

    if not approved:
        # Rejection means no upgrade. Keep the customer's existing level unchanged.
        return user

    user.verification_level = "Verified"
    try:
        db.commit()
        db.refresh(user)
    except Exception:
        db.rollback()
        raise
    return user


def block_customer(db: Session, user_id: int):
    """Block a customer so the account cannot be used until unblocked."""
    user = db.query(User).filter(User.user_id == user_id).first()
    if not user:
        raise HTTPException(status_code=404, detail="Customer not found")

    user.status = "Blocked"
    try:
        db.commit()
        db.refresh(user)
    except Exception:
        db.rollback()
        raise
    return user


def unblock_customer(db: Session, user_id: int):
    """Restore a blocked customer's status to Active."""
    user = db.query(User).filter(User.user_id == user_id).first()
    if not user:
        raise HTTPException(status_code=404, detail="Customer not found")

    user.status = "Active"
    try:
        db.commit()
        db.refresh(user)
    except Exception:
        db.rollback()
        raise
    return user
