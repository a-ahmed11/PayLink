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
        name=data.name.strip(), email=str(data.email).lower(), phone=data.phone.strip()
    )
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


def decide_verification(db: Session, user_id: int, approved: bool):
    user = db.query(User).filter(User.user_id == user_id).with_for_update().first()
    if not user:
        raise HTTPException(status_code=404, detail="Customer not found")
    if approved:
        user.verification_level = "Verified"
    db.commit()
    db.refresh(user)
    return user
