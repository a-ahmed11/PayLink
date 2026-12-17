"""Background worker for querying Unknown payments and recovering financial operations."""

import asyncio
import logging
from datetime import datetime, timedelta, timezone
from typing import Any

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.database import SessionLocal
from app.events.bus import event_bus
from app.integrations.container import get_biller_factory
from app.integrations.retry_commands import (
    UNKNOWN_STATUS_RETRY_MINUTES,
    QueryBillerStatusCommand,
)
from app.models.accounts import User
from app.models.catalog import Biller, BillerService
from app.models.payment import Payment
from app.models.payment_history import PaymentStatusHistory
from app.models.payment_retry import PaymentRetryAttempt
from app.payments.commission import credit_agent_commission
from app.payments.service import transition_payment
from app.payments.status import PaymentStatus
from app.wallet.service import capture_funds, release_funds

logger = logging.getLogger(__name__)

POLL_INTERVAL_SECONDS = 15


def _utc(value: datetime) -> datetime:
    """Normalize SQLite naive timestamps to UTC-aware datetimes."""
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)


def _unknown_since(db: Session, payment_id: int) -> datetime | None:
    history = (
        db.query(PaymentStatusHistory)
        .filter(
            PaymentStatusHistory.payment_id == payment_id,
            PaymentStatusHistory.new_status == PaymentStatus.UNKNOWN.value,
        )
        .order_by(PaymentStatusHistory.changed_at.desc())
        .first()
    )
    return _utc(history.changed_at) if history else None


def _claim_attempt(
    db: Session,
    payment_id: int,
    attempt_number: int,
    scheduled_at: datetime,
) -> PaymentRetryAttempt | None:
    """Persist the attempt before querying, preventing duplicate claims."""
    attempt = PaymentRetryAttempt(
        payment_id=payment_id,
        attempt_number=attempt_number,
        scheduled_at=scheduled_at.replace(tzinfo=None),
        outcome="STARTED",
    )
    try:
        db.add(attempt)
        db.commit()
        db.refresh(attempt)
        return attempt
    except IntegrityError:
        db.rollback()
        return None


def _finish_attempt(
    db: Session,
    attempt_id: int,
    outcome: str,
    error: str | None = None,
) -> None:
    attempt = db.get(PaymentRetryAttempt, attempt_id)
    if attempt is None:
        return

    attempt.outcome = outcome
    attempt.error = error[:500] if error else None
    attempt.completed_at = datetime.now(timezone.utc).replace(tzinfo=None)
    db.commit()


def _get_biller_name(db: Session, payment: Payment) -> str:
    result = (
        db.query(Biller.name)
        .join(BillerService, BillerService.biller_id == Biller.biller_id)
        .filter(BillerService.service_id == payment.service_id)
        .first()
    )
    if result is None:
        raise ValueError(f"No biller found for payment service {payment.service_id}")
    return result[0]


async def _publish_payment_event(
    db: Session,
    payment: Payment,
    event_type: str,
    reason: str,
) -> None:
    customer = db.get(User, payment.user_id)
    await event_bus.publish(
        event_type,
        {
            "event_type": event_type,
            "payment_reference": str(payment.payment_id),
            "amount": str(payment.amount),
            "reason": reason,
            "phone_number": customer.phone if customer else None,
            "email": customer.email if customer else None,
        },
    )


async def _recover_failed_payments(db: Session) -> int:
    """Retry releasing held funds for payments already marked Failed."""
    payment_ids = [
        row[0]
        for row in (
            db.query(Payment.payment_id)
            .filter(Payment.status == PaymentStatus.FAILED.value)
            .order_by(Payment.payment_id.asc())
            .all()
        )
    ]

    recovered = 0

    for payment_id in payment_ids:
        payment = db.get(Payment, payment_id)
        if payment is None:
            continue

        try:
            # The wallet operation is idempotent for the same reference.
            # If it already succeeded, repeating it will not release twice.
            release_funds(
                db=db,
                wallet_id=payment.wallet_id,
                amount=payment.total_amount,
                reference=str(payment.payment_id),
            )

            transition_payment(
                db,
                payment,
                PaymentStatus.REFUNDED,
                "Held funds successfully released to wallet",
            )

            await _publish_payment_event(
                db,
                payment,
                "payment.failed",
                "Biller confirmed failure; held funds released",
            )

            recovered += 1

        except Exception:
            db.rollback()
            logger.exception(
                "Failed to recover wallet release for payment_id=%s",
                payment_id,
            )

    return recovered


def _recover_completed_commissions(db: Session) -> int:
    """Retry missing agent commissions without capturing payment funds again."""
    payment_ids = [
        row[0]
        for row in (
            db.query(Payment.payment_id)
            .filter(
                Payment.status == PaymentStatus.COMPLETED.value,
                Payment.agent_id.isnot(None),
            )
            .order_by(Payment.payment_id.asc())
            .all()
        )
    ]

    recovered = 0

    for payment_id in payment_ids:
        payment = db.get(Payment, payment_id)
        if payment is None:
            continue

        try:
            # credit_agent_commission uses an idempotent ledger reference.
            # It can safely be called again if the commission already exists.
            credit_agent_commission(db, payment)
            recovered += 1

        except Exception:
            db.rollback()
            logger.exception(
                "Failed to recover agent commission for payment_id=%s",
                payment_id,
            )

    return recovered


async def _apply_result(
    db: Session,
    payment: Payment,
    status: str,
    message: str,
) -> str:
    """Apply a confirmed biller result to the wallet and payment state."""
    db.refresh(payment)

    if payment.status != PaymentStatus.UNKNOWN.value:
        return "SKIPPED_TERMINAL"

    reference = str(payment.payment_id)
    reason = message or f"Biller status query returned {status}"

    if status == "SUCCESS":
        capture_funds(
            db=db,
            wallet_id=payment.wallet_id,
            amount=payment.total_amount,
            reference=reference,
        )

        transition_payment(
            db,
            payment,
            PaymentStatus.COMPLETED,
            reason,
        )

        # If this fails, payment remains Completed.
        # The recovery worker retries only the commission.
        credit_agent_commission(db, payment)

        await _publish_payment_event(
            db,
            payment,
            "payment.completed",
            reason,
        )
        return "SUCCESS"

    if status == "FAILED":
        # Persist Failed before attempting the wallet release.
        transition_payment(
            db,
            payment,
            PaymentStatus.FAILED,
            reason,
        )

        # If this fails, the recovery worker finds the Failed payment
        # and retries release_funds in a later worker iteration.
        release_funds(
            db=db,
            wallet_id=payment.wallet_id,
            amount=payment.total_amount,
            reference=reference,
        )

        transition_payment(
            db,
            payment,
            PaymentStatus.REFUNDED,
            "Held funds successfully released to wallet",
        )

        await _publish_payment_event(
            db,
            payment,
            "payment.failed",
            reason,
        )
        return "FAILED"

    if status in {"PENDING", "UNKNOWN", "SENT_TO_BILLER"}:
        return "PENDING"

    raise ValueError(f"Unsupported biller query status: {status}")


async def _process_payment_attempt(
    db: Session,
    payment: Payment,
    attempt: PaymentRetryAttempt,
) -> None:
    try:
        biller_name = _get_biller_name(db, payment)

        command = QueryBillerStatusCommand(
            factory=get_biller_factory(),
            biller_name=biller_name,
            payment_reference=str(payment.payment_id),
        )

        # This command calls query_status only. It never calls pay().
        result: dict[str, Any] = dict(await command.execute())

        status = str(result.get("status", "")).strip().upper()
        message = str(result.get("message") or f"Status query: {status}")

        outcome = await _apply_result(db, payment, status, message)
        _finish_attempt(db, attempt.retry_attempt_id, outcome)

    except Exception as exc:
        db.rollback()
        logger.exception(
            "Unknown payment retry failed for payment_id=%s attempt=%s",
            payment.payment_id,
            attempt.attempt_number,
        )
        try:
            _finish_attempt(
                db,
                attempt.retry_attempt_id,
                "ERROR",
                f"{type(exc).__name__}: {exc}",
            )
        except Exception:
            db.rollback()
            logger.exception("Could not persist retry error")


async def run_due_unknown_payment_retries(
    now: datetime | None = None,
) -> int:
    """Recover financial operations, then run currently due Unknown queries."""
    current_time = _utc(now or datetime.now(timezone.utc))
    db = SessionLocal()
    claimed = 0

    try:
        # Recover previous partial financial operations first.
        # Newly failed payments from this iteration are handled next time.
        await _recover_failed_payments(db)
        _recover_completed_commissions(db)

        payments = (
            db.query(Payment)
            .filter(Payment.status == PaymentStatus.UNKNOWN.value)
            .order_by(Payment.created_at.asc())
            .all()
        )

        for payment in payments:
            unknown_since = _unknown_since(db, payment.payment_id)
            if unknown_since is None:
                continue

            completed_attempts = (
                db.query(PaymentRetryAttempt)
                .filter(PaymentRetryAttempt.payment_id == payment.payment_id)
                .count()
            )

            if completed_attempts >= len(UNKNOWN_STATUS_RETRY_MINUTES):
                continue

            attempt_number = completed_attempts + 1
            delay = UNKNOWN_STATUS_RETRY_MINUTES[attempt_number - 1]
            scheduled_at = unknown_since + timedelta(minutes=delay)

            if current_time < scheduled_at:
                continue

            attempt = _claim_attempt(
                db,
                payment.payment_id,
                attempt_number,
                scheduled_at,
            )
            if attempt is None:
                continue

            claimed += 1
            await _process_payment_attempt(db, payment, attempt)

        return claimed

    finally:
        db.close()


async def unknown_payment_retry_loop() -> None:
    """Poll for due Unknown payment queries until application shutdown."""
    logger.info("Unknown payment retry worker started")

    while True:
        try:
            await run_due_unknown_payment_retries()
        except asyncio.CancelledError:
            raise
        except Exception:
            logger.exception("Unknown payment retry worker iteration failed")

        await asyncio.sleep(POLL_INTERVAL_SECONDS)
