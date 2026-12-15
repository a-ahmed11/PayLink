from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.accounts.schemas import UserCreate, UserOut, VerificationDecision
from app.accounts.service import (
    block_customer,
    decide_verification,
    register_customer,
    unblock_customer,
)
from app.database import get_db
from app.models.accounts import User

router = APIRouter(tags=["Accounts"])


@router.post("/register", response_model=UserOut, status_code=201)
def register(data: UserCreate, db: Session = Depends(get_db)):
    """Register a customer and create their initially empty wallet."""
    return register_customer(db, data)


@router.get("/{user_id}", response_model=UserOut)
def get_customer(user_id: int, db: Session = Depends(get_db)):
    user = db.query(User).filter(User.user_id == user_id).first()
    if not user:
        raise HTTPException(status_code=404, detail="Customer not found")
    return user


@router.post("/{user_id}/verification", response_model=UserOut)
def verify_customer(
    user_id: int,
    decision: VerificationDecision,
    db: Session = Depends(get_db),
):
    """Apply an externally approved/rejected verification decision (demo workflow)."""
    return decide_verification(db, user_id, decision.approved)


@router.post("/{user_id}/block", response_model=UserOut)
def block_customer_route(user_id: int, db: Session = Depends(get_db)):
    """Block a customer account."""
    return block_customer(db, user_id)


@router.post("/{user_id}/unblock", response_model=UserOut)
def unblock_customer_route(user_id: int, db: Session = Depends(get_db)):
    """Unblock a customer account and restore Active status."""
    return unblock_customer(db, user_id)
