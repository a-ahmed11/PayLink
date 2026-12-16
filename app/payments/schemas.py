from decimal import Decimal
from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class PaymentCreate(BaseModel):
    user_id: int
    agent_id: int | None = None
    service_id: int
    amount: Decimal = Field(gt=0, max_digits=12, decimal_places=2)
    customer_fields: dict[str, Any]
    idempotency_key: str = Field(min_length=1, max_length=100)


class PaymentResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    payment_id: int
    user_id: int
    agent_id: int | None
    service_id: int
    amount: Decimal
    fee: Decimal
    total_amount: Decimal
    status: str
