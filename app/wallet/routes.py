from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.database import get_db
from app.wallet.schemas import TopUpCreate, TopUpOut, WalletOut
from app.wallet.service import top_up, wallet_details

router = APIRouter(tags=["Wallet"])


@router.get("/{user_id}", response_model=WalletOut)
def get_wallet(user_id: int, db: Session = Depends(get_db)):
    return wallet_details(db, user_id)


@router.post("/{user_id}/topups", response_model=TopUpOut, status_code=201)
def create_topup(user_id: int, data: TopUpCreate, db: Session = Depends(get_db)):
    return top_up(db, user_id, data.amount, data.method, data.simulate_success)
