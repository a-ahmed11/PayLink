import hashlib
import json
from decimal import Decimal

from sqlalchemy.orm import Session

from app.models.payment import Payment
from app.models.payment_history import PaymentStatusHistory
from app.payments.status import PaymentStatus, can_transition
from app.payments.validation import validate_customer_fields


def transition_payment(
    db: Session, payment: Payment, new_status: PaymentStatus, reason: str
):
    if not reason or not reason.strip():
        raise ValueError("Reason is required")

    if not can_transition(PaymentStatus(payment.status), new_status):
        raise ValueError(
            f"Invalid payment transition: {payment.status} -> {new_status.value}"
        )

    old_status = PaymentStatus(payment.status)
    payment.status = new_status.value

    history = PaymentStatusHistory(
        payment_id=payment.payment_id,
        old_status=old_status.value,
        new_status=new_status.value,
        reason=reason,
    )

    try:
        db.add(history)
        db.commit()
        db.refresh(payment)
        return payment
    except Exception:
        db.rollback()
        raise


def process_payment(
    db: Session,
    user_id: int,
    wallet_id: int,
    service_id: int,
    amount: Decimal,
    fee: Decimal,
    total_amount: Decimal,
    idempotency_key: str,
    customer_fields: dict,
):
    # 1. Validate the request
    if amount <= 0:
        raise ValueError("Amount must be positive")

    if not idempotency_key or not idempotency_key.strip():
        raise ValueError("Idempotency key is required")

    # 2. Validate customer fields before creating the payment
    validate_customer_fields(db, service_id, customer_fields)

    # 3. Generate a hash representing the request
    request_data = {
        "user_id": user_id,
        "wallet_id": wallet_id,
        "service_id": service_id,
        "amount": str(amount),
        "fee": str(fee),
        "total_amount": str(total_amount),
        "customer_fields": customer_fields,
    }

    request_string = json.dumps(request_data, sort_keys=True, default=str)

    request_hash = hashlib.sha256(request_string.encode()).hexdigest()

    # 4. Check whether this request was already processed
    existing_payment = (
        db.query(Payment)
        .filter(Payment.user_id == user_id, Payment.idempotency_key == idempotency_key)
        .first()
    )

    if existing_payment:
        if existing_payment.request_hash != request_hash:
            raise ValueError("Idempotency key was already used with different data")

        return existing_payment

    # 5. Create a new payment
    payment = Payment(
        user_id=user_id,
        wallet_id=wallet_id,
        service_id=service_id,
        amount=amount,
        fee=fee,
        total_amount=total_amount,
        status=PaymentStatus.INITIATED.value,
        idempotency_key=idempotency_key,
        request_hash=request_hash,
    )

    try:
        db.add(payment)
        db.flush()

        # Record the initial payment status
        history = PaymentStatusHistory(
            payment_id=payment.payment_id,
            old_status=None,
            new_status=PaymentStatus.INITIATED.value,
            reason="Payment initiated",
        )

        db.add(history)
        db.commit()
        db.refresh(payment)

        return payment

    except Exception:
        db.rollback()
        raise
