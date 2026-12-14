import pytest

from app.payments.status import PaymentStatus, can_transition


@pytest.mark.parametrize(
    "current_status, new_status",
    [
        (PaymentStatus.INITIATED, PaymentStatus.FUNDS_HELD),
        (PaymentStatus.FUNDS_HELD, PaymentStatus.SENT_TO_BILLER),
        (PaymentStatus.SENT_TO_BILLER, PaymentStatus.COMPLETED),
        (PaymentStatus.SENT_TO_BILLER, PaymentStatus.UNKNOWN),
        (PaymentStatus.UNKNOWN, PaymentStatus.COMPLETED),
        (PaymentStatus.UNKNOWN, PaymentStatus.FAILED),
        (PaymentStatus.FAILED, PaymentStatus.REFUNDED),
    ],
)
def test_valid_transitions(current_status, new_status):
    assert can_transition(current_status, new_status) is True


@pytest.mark.parametrize(
    "current_status, new_status",
    [
        (PaymentStatus.COMPLETED, PaymentStatus.FAILED),
        (PaymentStatus.REJECTED, PaymentStatus.FUNDS_HELD),
        (PaymentStatus.REFUNDED, PaymentStatus.COMPLETED),
        (PaymentStatus.INITIATED, PaymentStatus.COMPLETED),
    ],
)
def test_invalid_transitions(current_status, new_status):
    assert can_transition(current_status, new_status) is False
