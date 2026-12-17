"""TopUpNet callback consumer owned by Payment Processing."""

from collections.abc import Mapping
from typing import Any

from sqlalchemy.orm import Session

from app.database import SessionLocal
from app.events.bus import event_bus
from app.models.accounts import User
from app.models.payment import Payment
from app.payments.commission import credit_agent_commission
from app.payments.service import transition_payment
from app.payments.status import PaymentStatus
from app.wallet.service import capture_funds, release_funds


class TopUpNetCallbackConsumer:
    """Apply authenticated TopUpNet outcomes to payment and wallet state."""

    def __init__(self) -> None:
        self.event_bus = event_bus
        self.event_bus.subscribe(
            "topupnet.callback.received",
            self.handle,
        )

    async def handle(self, payload: Mapping[str, Any]) -> None:
        payment_reference = str(payload.get("payment_reference", "")).strip()
        outcome = str(payload.get("outcome", "")).strip().upper()

        if not payment_reference.isdigit():
            raise ValueError("Callback payment_reference must be numeric")

        if outcome not in {"SUCCESS", "FAILED"}:
            raise ValueError(f"Unsupported TopUpNet outcome: {outcome}")

        db: Session = SessionLocal()

        try:
            payment = db.get(Payment, int(payment_reference))

            if payment is None:
                raise ValueError(f"Payment {payment_reference} was not found")

            current_status = payment.status

            # Retry commission if a previous SUCCESS callback completed
            # the payment but failed while crediting the agent commission.
            if outcome == "SUCCESS" and current_status == PaymentStatus.COMPLETED.value:
                credit_agent_commission(db, payment)
                return

            # Allow processing callbacks for payments awaiting a biller result.
            eligible = current_status in {
                PaymentStatus.SENT_TO_BILLER.value,
                PaymentStatus.UNKNOWN.value,
            }

            # Allow retrying a failed payment that has not been refunded yet.
            retrying_failure = (
                outcome == "FAILED" and current_status == PaymentStatus.FAILED.value
            )

            if not eligible and not retrying_failure:
                return

            reason = str(
                payload.get("reason") or f"TopUpNet confirmed {outcome.lower()}"
            )

            amount = payment.total_amount
            wallet_id = payment.wallet_id
            reference = str(payment.payment_id)

            if outcome == "SUCCESS":
                capture_funds(
                    db=db,
                    wallet_id=wallet_id,
                    amount=amount,
                    reference=reference,
                )

                transition_payment(
                    db,
                    payment,
                    PaymentStatus.COMPLETED,
                    reason,
                )

                credit_agent_commission(db, payment)
                event_type = "payment.completed"

            else:
                # Record failure before releasing the held funds.
                if not retrying_failure:
                    transition_payment(
                        db,
                        payment,
                        PaymentStatus.FAILED,
                        reason,
                    )

                # Idempotent: safe to retry after a partial failure.
                release_funds(
                    db=db,
                    wallet_id=wallet_id,
                    amount=amount,
                    reference=reference,
                )

                transition_payment(
                    db,
                    payment,
                    PaymentStatus.REFUNDED,
                    "Held funds successfully released to wallet",
                )

                event_type = "payment.failed"

            customer = db.get(User, payment.user_id)

            await self.event_bus.publish(
                event_type,
                {
                    "event_type": event_type,
                    "payment_reference": reference,
                    "amount": str(payment.amount),
                    "reason": reason,
                    "phone_number": customer.phone if customer else None,
                    "email": customer.email if customer else None,
                },
            )

        except Exception:
            db.rollback()
            raise

        finally:
            db.close()


topupnet_callback_consumer = TopUpNetCallbackConsumer()
