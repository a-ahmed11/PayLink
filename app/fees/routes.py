from decimal import Decimal
from enum import Enum

from fastapi import APIRouter

from app.fees.service import calculate_fee

router = APIRouter()


class ServiceType(str, Enum):
    ELECTRICITY = "electricity"
    WATER = "water"
    MOBILE = "mobile"
    INTERNET = "internet"

@router.get("/calculateFee")
def calculateFee(
    amount: Decimal,
    service_type: ServiceType
):

    fee = calculate_fee(amount, service_type.value)

    return {
        "amount": amount,
        "service_type": service_type.value,
        "fee": fee,
        "total": amount + fee
    }