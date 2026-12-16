
from decimal import Decimal

import pytest

from app.fees.service import calculate_fee


@pytest.mark.parametrize(
    ("amount", "service_type", "expected"),
    [
        (Decimal("100"), "electricity", Decimal("2.50")),
        (Decimal("100"), "water", Decimal("2.50")),
        (Decimal("100"), "mobile", Decimal("1.50")),
        (Decimal("50"), "mobile", Decimal("1.00")),
        (Decimal("200"), "internet", Decimal("2.00")),
        (Decimal("200.01"), "internet", Decimal("4.00")),
        (Decimal("500"), "internet", Decimal("4.00")),
    ],
)
def test_calculate_fee(amount, service_type, expected):
    assert calculate_fee(amount, service_type) == expected


def test_calculate_fee_rejects_unsupported_service():
    with pytest.raises(ValueError, match="Unsupported service type"):
        calculate_fee(Decimal("100"), "gas")
