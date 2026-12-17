import hashlib
import json
import logging
from decimal import Decimal

from fastapi import HTTPException
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.events.bus import event_bus
from app.integrations.base_adapter import BillerIntegrationError
from app.integrations.container import get_biller_factory
from app.models.accounts import User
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

logger = logging.getLogger(__name__)


async def publish_payment_event(
    db: Session,
    payment: Payment,
    event_name: str,
    reason: str,
):
    user = db.get(User, payment.user_id)

    if user is None:
        logger.error(
            "Cannot publish %s: user not found for payment %s",
            event_name,
            payment.payment_id,
        )
        return

    payload = {
        "event_type": event_name,
        "payment_reference": str(payment.payment_id),
        "phone_number": user.phone,
        "amount": str(payment.amount),
        "reason": reason,
        "email": user.email,
    }

    try:
        await event_bus.publish(event_name, payload)
    except Exception:
        logger.exception(
            "Failed to publish %s for payment %s",
            event_name,
            payment.payment_id,
        )


def transition_payment(
    db: Session,
    payment: Payment,
    new_status: PaymentStatus,
    reason: str,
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

        if existing_payment.status == PaymentStatus.COMPLETED.value:
            credit_agent_commission(db, existing_payment)

        return existing_payment

    # 6. Apply fraud checks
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

    except IntegrityError as err:
        db.rollback()

        # Another concurrent request may have created this payment.
        existing_payment = (
            db.query(Payment)
            .filter(
                Payment.user_id == user_id,
                Payment.idempotency_key == idempotency_key,
            )
            .first()
        )

        if existing_payment is None:
            raise

        if existing_payment.request_hash != request_hash:
            raise ValueError(
                "Idempotency key was already used with different data"
            ) from err

        if existing_payment.status == PaymentStatus.COMPLETED.value:
            credit_agent_commission(db, existing_payment)

        return existing_payment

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

    # 9. FundsHeld
    transition_payment(
        db,
        payment,
        PaymentStatus.FUNDS_HELD,
        "Funds successfully held in wallet",
    )

    # 10. SentToBiller
    transition_payment(
        db,
        payment,
        PaymentStatus.SENT_TO_BILLER,
        "Payment request is being sent to biller",
    )

    # 11. Call biller adapter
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
        reason = f"Biller integration error: {exc}"

        transition_payment(
            db,
            payment,
            PaymentStatus.UNKNOWN,
            reason,
        )

        await publish_payment_event(
            db,
            payment,
            "payment.unknown",
            reason,
        )

        return payment

    # 12. Handle biller response
    biller_status = str(result.get("status", "UNKNOWN")).strip().upper()

    if biller_status == "SUCCESS":
        capture_funds(
            db=db,
            wallet_id=wallet_id,
            amount=total_amount,
            reference=payment_reference,
        )

        success_reason = "Biller confirmed successful payment"

        transition_payment(
            db,
            payment,
            PaymentStatus.COMPLETED,
            success_reason,
        )

        credit_agent_commission(db, payment)

        await publish_payment_event(
            db,
            payment,
            "payment.completed",
            success_reason,
        )

    elif biller_status == "FAILED":
        failure_reason = result.get(
            "message",
            "Biller confirmed payment failure",
        )

        transition_payment(
            db,
            payment,
            PaymentStatus.FAILED,
            failure_reason,
        )

        release_funds(
            db=db,
            wallet_id=wallet_id,
            amount=total_amount,
            reference=payment_reference,
        )

        refund_reason = "Held funds successfully released to wallet"

        transition_payment(
            db,
            payment,
            PaymentStatus.REFUNDED,
            refund_reason,
        )

        await publish_payment_event(
            db,
            payment,
            "payment.failed",
            failure_reason,
        )

    else:
        unknown_reason = f"Biller returned uncertain status: {biller_status}"

        transition_payment(
            db,
            payment,
            PaymentStatus.UNKNOWN,
            unknown_reason,
        )

        await publish_payment_event(
            db,
            payment,
            "payment.unknown",
            unknown_reason,
        )

    return payment
