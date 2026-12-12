from decimal import Decimal
from enum import Enum

class ServiceType(str, Enum):
    electricity = "electricity"
    water = "water"
    mobile = "mobile"
    internet = "internet"

def calculate_fee(amount: Decimal, service_type: str) -> Decimal:

    if service_type in ["electricity", "water"]:
        return Decimal("2.50")

    elif service_type == "mobile":
        fee = amount * Decimal("0.015")
        return max(fee, Decimal("1.00"))

    elif service_type == "internet":
        if amount <= Decimal("200"):
            return Decimal("2.00")
        else:
            return Decimal("4.00")

    else:
        raise ValueError("Unsupported service type")


