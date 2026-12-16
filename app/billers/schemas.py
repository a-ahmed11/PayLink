from datetime import datetime
from decimal import Decimal
from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class RequiredFieldCreate(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    label: str = Field(min_length=1, max_length=120)
    data_type: str = "string"
    is_required: bool = True
    help_text: str | None = None


class ServiceCreate(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    service_type: str = Field(min_length=1, max_length=40)
    min_amount: Decimal | None = Field(
        default=None, gt=0, max_digits=10, decimal_places=2
    )
    max_amount: Decimal | None = Field(
        default=None, gt=0, max_digits=10, decimal_places=2
    )
    required_fields: list[RequiredFieldCreate] = Field(default_factory=list)


class BillerCreate(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    integration_type: str = "REST_JSON"


class BillerUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=120)
    integration_type: str | None = None
    is_active: bool | None = None


class ServiceUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=120)
    service_type: str | None = None
    min_amount: Decimal | None = Field(
        default=None, gt=0, max_digits=10, decimal_places=2
    )
    max_amount: Decimal | None = Field(
        default=None, gt=0, max_digits=10, decimal_places=2
    )
    is_active: bool | None = None


class PromotionCreate(BaseModel):
    start_at: datetime
    end_at: datetime


class PromotionUpdate(BaseModel):
    start_at: datetime | None = None
    end_at: datetime | None = None
    is_active: bool | None = None


class RequiredFieldOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    required_field_id: int
    name: str
    label: str
    data_type: str
    is_required: bool
    help_text: str | None


class ServiceOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    service_id: int
    biller_id: int
    name: str
    service_type: str
    min_amount: Decimal
    max_amount: Decimal
    is_active: bool
    required_fields: list[RequiredFieldOut]


class BillerOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    biller_id: int
    name: str
    integration_type: str
    is_active: bool
    services: list[ServiceOut]


class PromotionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    promotion_id: int
    biller_id: int
    start_at: datetime
    end_at: datetime
    is_active: bool
    created_at: datetime


class BillInquiryRequest(BaseModel):
    customer_fields: dict[str, Any] = Field(default_factory=dict)


class BillInquiryResponse(BaseModel):
    service_id: int
    biller: str
    service_name: str
    status: str
    bill_amount: Decimal
    fee: Decimal
    total_amount: Decimal
    biller_reference: str | None = None
    message: str | None = None
