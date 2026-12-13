from datetime import datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field


class TopUpCreate(BaseModel):
    amount: Decimal = Field(gt=0, max_digits=10, decimal_places=2)
    method: str
    simulate_success: bool = True


class LedgerOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    ledger_entry_id: int
    entry_type: str
    bucket: str
    direction: str
    amount: Decimal
    reason: str
    reference: str | None
    created_at: datetime


class TopUpOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    topup_id: int
    wallet_id: int
    amount: Decimal
    method: str
    simulate_success: bool = True
    status: str
    created_at: datetime
    completed_at: datetime | None


class WalletOut(BaseModel):
    wallet_id: int
    user_id: int
    available_balance: Decimal
    held_balance: Decimal
    history: list[LedgerOut]
