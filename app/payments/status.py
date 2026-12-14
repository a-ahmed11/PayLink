from enum import Enum


class PaymentStatus(str, Enum):
    INITIATED = "Initiated"
    FUNDS_HELD = "FundsHeld"
    SENT_TO_BILLER = "SentToBiller"
    COMPLETED = "Completed"
    FAILED = "Failed"
    UNKNOWN = "Unknown"
    REJECTED = "Rejected"
    REFUNDED = "Refunded"


ALLOWED_TRANSITIONS = {
    PaymentStatus.INITIATED: {
        PaymentStatus.FUNDS_HELD,
        PaymentStatus.REJECTED,
    },
    PaymentStatus.FUNDS_HELD: {
        PaymentStatus.SENT_TO_BILLER,
    },
    PaymentStatus.SENT_TO_BILLER: {
        PaymentStatus.COMPLETED,
        PaymentStatus.FAILED,
        PaymentStatus.UNKNOWN,
    },
    PaymentStatus.UNKNOWN: {
        PaymentStatus.COMPLETED,
        PaymentStatus.FAILED,
    },
    PaymentStatus.FAILED: {PaymentStatus.REFUNDED},
    PaymentStatus.COMPLETED: set(),
    PaymentStatus.REJECTED: set(),
    PaymentStatus.REFUNDED: set(),
}


def can_transition(current_status: PaymentStatus, new_status: PaymentStatus) -> bool:
    return new_status in ALLOWED_TRANSITIONS.get(current_status, set())
