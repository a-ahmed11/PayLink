import hashlib
import json
from decimal import Decimal

from fastapi import HTTPException
from sqlalchemy.orm import Session

from app.integrations.base_adapter import BillerIntegrationError
from app.integrations.container import get_biller_factory
from app.models.payment import Payment
from app.models.payment_history import PaymentStatusHistory
from app.payments.commission import (
    credit_agent_commission,
    validate_agent,
)
from app.payments.fraud import check_fraud_rules
from app.payments.request_builder import (
    build_adapter_request,
    build_biller_request,
)
from app.payments.status import PaymentStatus, can_transition
from app.payments.validation import validate_customer_fields
from app.wallet.service import capture_funds, hold_funds, release_funds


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


async def process_payment(
    db: Session,
    user_id: int,
    wallet_id: int,
    service_id: int,
    amount: Decimal,
    fee: Decimal,
    total_amount: Decimal,
    idempotency_key: str,
    customer_fields: dict,
    agent_id: int | None = None,
):
    # 1. Validate request
    if amount <= 0:
        raise ValueError("Amount must be positive")

    if fee < 0:
        raise ValueError("Fee cannot be negative")

    if total_amount != amount + fee:
        raise ValueError("Total amount must equal amount + fee")

    if not idempotency_key or not idempotency_key.strip():
        raise ValueError("Idempotency key is required")

    # 2. Validate agent
    validate_agent(db, agent_id)

    # 3. Validate customer fields
    validate_customer_fields(db, service_id, customer_fields)

    # 4. Generate request hash
    request_data = {
        "user_id": user_id,
        "agent_id": agent_id,
        "wallet_id": wallet_id,
        "service_id": service_id,
        "amount": str(amount),
        "fee": str(fee),
        "total_amount": str(total_amount),
        "customer_fields": customer_fields,
    }

    request_string = json.dumps(request_data, sort_keys=True, default=str)
    request_hash = hashlib.sha256(request_string.encode()).hexdigest()

    # 5. Check idempotency before fraud checks.
    # A retry with the same key is not a new payment attempt.
    existing_payment = (
        db.query(Payment)
        .filter(
            Payment.user_id == user_id,
            Payment.idempotency_key == idempotency_key,
        )
        .first()
    )

    if existing_payment:
        if existing_payment.request_hash != request_hash:
            raise ValueError("Idempotency key was already used with different data")

        # Retry commission credit if the payment was already completed.
        if existing_payment.status == PaymentStatus.COMPLETED.value:
            credit_agent_commission(db, existing_payment)

        return existing_payment

    # 6. Apply fraud checks before creating the payment
    # or holding any funds.
    check_fraud_rules(
        db=db,
        user_id=user_id,
        amount=amount,
    )

    # 7. Create payment
    payment = Payment(
        user_id=user_id,
        agent_id=agent_id,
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

        history = PaymentStatusHistory(
            payment_id=payment.payment_id,
            old_status=None,
            new_status=PaymentStatus.INITIATED.value,
            reason="Payment initiated",
        )

        db.add(history)
        db.commit()
        db.refresh(payment)

    except Exception:
        db.rollback()
        raise

    payment_reference = str(payment.payment_id)

    # 8. Hold total amount in wallet
    try:
        hold_funds(
            db=db,
            wallet_id=wallet_id,
            amount=total_amount,
            reference=payment_reference,
        )

    except HTTPException as exc:
        transition_payment(
            db,
            payment,
            PaymentStatus.REJECTED,
            f"Funds hold failed: {exc.detail}",
        )
        return payment

    # 9. Update status to FundsHeld
    transition_payment(
        db,
        payment,
        PaymentStatus.FUNDS_HELD,
        "Funds successfully held in wallet",
    )

    # 10. Update status to SentToBiller
    transition_payment(
        db,
        payment,
        PaymentStatus.SENT_TO_BILLER,
        "Payment request is being sent to biller",
    )

    # 11. Build biller request and call adapter
    try:
        biller_request = build_biller_request(
            db=db,
            payment=payment,
            customer_fields=customer_fields,
        )

        adapter_request = build_adapter_request(biller_request)

        factory = get_biller_factory()
        adapter = factory.create(biller_request["biller_name"])

        result = await adapter.pay(adapter_request)

    except BillerIntegrationError as exc:
        # A communication/integration error may mean
        # the biller processed the payment but we did not receive its result.
        transition_payment(
            db,
            payment,
            PaymentStatus.UNKNOWN,
            f"Biller integration error: {exc}",
        )
        return payment

    # 12. Handle biller response
    biller_status = str(result.get("status", "UNKNOWN")).strip().upper()

    if biller_status == "SUCCESS":
        # Capture the held amount
        capture_funds(
            db=db,
            wallet_id=wallet_id,
            amount=total_amount,
            reference=payment_reference,
        )

        transition_payment(
            db,
            payment,
            PaymentStatus.COMPLETED,
            "Biller confirmed successful payment",
        )

        # Credit agent commission after successful completion.
        credit_agent_commission(db, payment)

    elif biller_status == "FAILED":
        # Mark payment as failed first
        transition_payment(
            db,
            payment,
            PaymentStatus.FAILED,
            result.get("message", "Biller confirmed payment failure"),
        )

        # Release held amount
        release_funds(
            db=db,
            wallet_id=wallet_id,
            amount=total_amount,
            reference=payment_reference,
        )

        # Mark payment as refunded after successful release
        transition_payment(
            db,
            payment,
            PaymentStatus.REFUNDED,
            "Held funds successfully released to wallet",
        )

    else:
        # PENDING / UNKNOWN / unrecognized response
        # Keep funds held until status is confirmed.
        transition_payment(
            db,
            payment,
            PaymentStatus.UNKNOWN,
            f"Biller returned uncertain status: {biller_status}",
        )

    return payment
