from abc import ABC, abstractmethod
from decimal import ROUND_HALF_UP, Decimal

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models.accounts import LedgerEntry, User, Wallet
from app.models.payment import Payment


class CommissionStrategy(ABC):
    @abstractmethod
    def calculate(self, service_fee: Decimal) -> Decimal:
        pass


class PercentageCommissionStrategy(CommissionStrategy):
    def __init__(self, percentage: Decimal):
        if percentage < 0 or percentage > 100:
            raise ValueError("Commission percentage must be between 0 and 100")

        self.percentage = percentage

    def calculate(self, service_fee: Decimal) -> Decimal:
        if service_fee < 0:
            raise ValueError("Service fee cannot be negative")

        commission = service_fee * self.percentage / Decimal("100")

        return commission.quantize(
            Decimal("0.01"),
            rounding=ROUND_HALF_UP,
        )


AGENT_COMMISSION_STRATEGY = PercentageCommissionStrategy(Decimal("40"))


def credit_agent_commission(db: Session, payment: Payment):
    if payment.status != "Completed":
        raise ValueError("Commission can only be credited for completed payments")

    if payment.agent_id is None:
        return None

    agent = db.query(User).filter(User.user_id == payment.agent_id).first()

    if not agent:
        raise ValueError("Agent not found")

    if agent.role != "Agent":
        raise ValueError("The user is not an agent")

    if agent.status != "Active":
        raise ValueError("Agent account is not active")

    agent_wallet = db.query(Wallet).filter(Wallet.user_id == agent.user_id).first()

    if not agent_wallet:
        raise ValueError("Agent wallet not found")

    commission = AGENT_COMMISSION_STRATEGY.calculate(Decimal(str(payment.fee)))

    if commission == Decimal("0.00"):
        return None

    commission_reference = f"COMMISSION-{payment.payment_id}"

    def find_existing_commission():
        return (
            db.query(LedgerEntry)
            .filter(
                LedgerEntry.wallet_id == agent_wallet.wallet_id,
                LedgerEntry.entry_type == "Commission",
                LedgerEntry.reference == commission_reference,
            )
            .first()
        )

    existing_entry = find_existing_commission()

    if existing_entry:
        return existing_entry

    commission_entry = LedgerEntry(
        wallet_id=agent_wallet.wallet_id,
        entry_type="Commission",
        bucket="available",
        direction="credit",
        amount=commission,
        reason=f"Agent commission for payment {payment.payment_id}",
        reference=commission_reference,
    )

    try:
        db.add(commission_entry)
        db.commit()
        db.refresh(commission_entry)
        return commission_entry

    except IntegrityError:
        db.rollback()

        # Another concurrent request may have inserted this commission.
        existing_entry = find_existing_commission()

        if existing_entry:
            return existing_entry

        raise

    except Exception:
        db.rollback()
        raise


def validate_agent(db: Session, agent_id: int | None):
    if agent_id is None:
        return None

    agent = db.query(User).filter(User.user_id == agent_id).first()

    if not agent:
        raise ValueError("Agent not found")

    if agent.role != "Agent":
        raise ValueError("The user is not an agent")

    if agent.status != "Active":
        raise ValueError("Agent account is not active")

    agent_wallet = db.query(Wallet).filter(Wallet.user_id == agent.user_id).first()

    if not agent_wallet:
        raise ValueError("Agent wallet not found")

    return agent
