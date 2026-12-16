import asyncio
from decimal import Decimal

import pytest

from app.integrations.base_adapter import BillerTimeoutError
from app.models.accounts import LedgerEntry, User, Wallet
from app.models.catalog import Biller, BillerService
from app.models.payment import Payment
from app.models.payment_history import PaymentStatusHistory
from app.payments.service import process_payment, transition_payment
from app.payments.status import PaymentStatus
from app.wallet.service import balances


@pytest.fixture
def sample_payment(db_session):
    user = User(
        name="Test User",
        email="test@example.com",
        phone="01000000000",
    )
    db_session.add(user)
    db_session.flush()

    wallet = Wallet(user_id=user.user_id)

    biller = Biller(name="Test Biller")
    db_session.add_all([wallet, biller])
    db_session.flush()

    service = BillerService(
        biller_id=biller.biller_id,
        name="Electricity",
        service_type="Electricity",
    )
    db_session.add(service)
    db_session.flush()

    payment = Payment(
        user_id=user.user_id,
        wallet_id=wallet.wallet_id,
        service_id=service.service_id,
        amount=100,
        fee=5,
        total_amount=105,
        status=PaymentStatus.INITIATED.value,
        idempotency_key="test-key-001",
        request_hash="test-hash",
    )

    db_session.add(payment)
    db_session.commit()

    return payment


def test_transition_payment_success(db_session, sample_payment):
    result = transition_payment(
        db=db_session,
        payment=sample_payment,
        new_status=PaymentStatus.FUNDS_HELD,
        reason="Funds successfully held",
    )

    assert result.status == PaymentStatus.FUNDS_HELD.value

    history = (
        db_session.query(PaymentStatusHistory)
        .filter_by(payment_id=sample_payment.payment_id)
        .first()
    )

    assert history is not None
    assert history.old_status == PaymentStatus.INITIATED.value
    assert history.new_status == PaymentStatus.FUNDS_HELD.value
    assert history.reason == "Funds successfully held"


def test_transition_payment_invalid(db_session, sample_payment):
    with pytest.raises(ValueError, match="Invalid payment transition"):
        transition_payment(
            db=db_session,
            payment=sample_payment,
            new_status=PaymentStatus.COMPLETED,
            reason="Trying to skip payment steps",
        )

    assert sample_payment.status == PaymentStatus.INITIATED.value

    history = (
        db_session.query(PaymentStatusHistory)
        .filter_by(payment_id=sample_payment.payment_id)
        .first()
    )

    assert history is None


@pytest.mark.parametrize("reason", ["", "   ", "\t"])
def test_transition_payment_empty_reason(db_session, sample_payment, reason):
    with pytest.raises(ValueError, match="Reason is required"):
        transition_payment(
            db=db_session,
            payment=sample_payment,
            new_status=PaymentStatus.FUNDS_HELD,
            reason=reason,
        )

    assert sample_payment.status == PaymentStatus.INITIATED.value

    history = (
        db_session.query(PaymentStatusHistory)
        .filter_by(payment_id=sample_payment.payment_id)
        .first()
    )

    assert history is None


def test_transition_payment_rollback_on_commit_failure(
    db_session, sample_payment, monkeypatch
):
    def mock_commit():
        raise Exception("Database commit failed")

    monkeypatch.setattr(db_session, "commit", mock_commit)

    with pytest.raises(Exception, match="Database commit failed"):
        transition_payment(
            db=db_session,
            payment=sample_payment,
            new_status=PaymentStatus.FUNDS_HELD,
            reason="Funds held",
        )

    assert sample_payment.status == PaymentStatus.INITIATED.value

    history = (
        db_session.query(PaymentStatusHistory)
        .filter_by(payment_id=sample_payment.payment_id)
        .first()
    )

    assert history is None


def test_transition_payment_creates_only_one_history(db_session, sample_payment):
    transition_payment(
        db=db_session,
        payment=sample_payment,
        new_status=PaymentStatus.FUNDS_HELD,
        reason="Funds held",
    )

    history_count = (
        db_session.query(PaymentStatusHistory)
        .filter_by(payment_id=sample_payment.payment_id)
        .count()
    )

    assert history_count == 1


def test_process_payment_success_captures_held_funds(
    db_session, sample_service, monkeypatch
):
    # Arrange: create customer and wallet
    user = User(
        name="Integration Test",
        email="integration@example.com",
        phone="01000000111",
    )
    db_session.add(user)
    db_session.flush()

    wallet = Wallet(user_id=user.user_id)
    db_session.add(wallet)
    db_session.flush()

    # Give the wallet an opening balance
    db_session.add(
        LedgerEntry(
            wallet_id=wallet.wallet_id,
            entry_type="TopUp",
            bucket="available",
            direction="credit",
            amount=Decimal("1000.00"),
            reason="Test opening balance",
            reference="TEST-INTEGRATION-TOPUP",
        )
    )
    db_session.commit()

    # Mock the biller adapter
    class FakeAdapter:
        async def pay(self, request):
            assert request["meter_number"] == "123456789"
            assert request["amount"] == Decimal("100.00")

            return {
                "status": "SUCCESS",
                "message": "Payment successful",
            }

    class FakeFactory:
        def create(self, biller_name):
            assert biller_name == "TestElectroCo"
            return FakeAdapter()

    monkeypatch.setattr(
        "app.payments.service.get_biller_factory",
        lambda: FakeFactory(),
    )

    # Act
    payment = asyncio.run(
        process_payment(
            db=db_session,
            user_id=user.user_id,
            wallet_id=wallet.wallet_id,
            service_id=sample_service.service_id,
            amount=Decimal("100.00"),
            fee=Decimal("5.00"),
            total_amount=Decimal("105.00"),
            idempotency_key="integration-success-001",
            customer_fields={"meter_number": "123456789"},
        )
    )

    # Assert: payment completed
    assert payment.status == PaymentStatus.COMPLETED.value

    # Assert: held funds were captured
    wallet_balances = balances(db_session, wallet.wallet_id)

    assert wallet_balances["available"] == Decimal("895.00")
    assert wallet_balances["held"] == Decimal("0.00")

    # Assert: payment history
    history = (
        db_session.query(PaymentStatusHistory)
        .filter_by(payment_id=payment.payment_id)
        .order_by(PaymentStatusHistory.history_id)
        .all()
    )

    statuses = [item.new_status for item in history]

    assert statuses == [
        PaymentStatus.INITIATED.value,
        PaymentStatus.FUNDS_HELD.value,
        PaymentStatus.SENT_TO_BILLER.value,
        PaymentStatus.COMPLETED.value,
    ]


def test_process_payment_failure_releases_held_funds(
    db_session, sample_service, monkeypatch
):
    user = User(
        name="Failed Integration",
        email="failed-integration@example.com",
        phone="01000000112",
    )
    db_session.add(user)
    db_session.flush()

    wallet = Wallet(user_id=user.user_id)
    db_session.add(wallet)
    db_session.flush()

    db_session.add(
        LedgerEntry(
            wallet_id=wallet.wallet_id,
            entry_type="TopUp",
            bucket="available",
            direction="credit",
            amount=Decimal("1000.00"),
            reason="Test opening balance",
            reference="TEST-FAILED-TOPUP",
        )
    )
    db_session.commit()

    class FakeAdapter:
        async def pay(self, request):
            return {
                "status": "FAILED",
                "message": "Biller rejected payment",
            }

    class FakeFactory:
        def create(self, biller_name):
            return FakeAdapter()

    monkeypatch.setattr(
        "app.payments.service.get_biller_factory",
        lambda: FakeFactory(),
    )

    payment = asyncio.run(
        process_payment(
            db=db_session,
            user_id=user.user_id,
            wallet_id=wallet.wallet_id,
            service_id=sample_service.service_id,
            amount=Decimal("100.00"),
            fee=Decimal("5.00"),
            total_amount=Decimal("105.00"),
            idempotency_key="integration-failed-001",
            customer_fields={"meter_number": "123456789"},
        )
    )

    assert payment.status == PaymentStatus.REFUNDED.value

    wallet_balances = balances(db_session, wallet.wallet_id)

    assert wallet_balances["available"] == Decimal("1000.00")
    assert wallet_balances["held"] == Decimal("0.00")

    history = (
        db_session.query(PaymentStatusHistory)
        .filter_by(payment_id=payment.payment_id)
        .all()
    )

    statuses = [item.new_status for item in history]

    assert statuses == [
        PaymentStatus.INITIATED.value,
        PaymentStatus.FUNDS_HELD.value,
        PaymentStatus.SENT_TO_BILLER.value,
        PaymentStatus.FAILED.value,
        PaymentStatus.REFUNDED.value,
    ]


def test_process_payment_pending_keeps_funds_held(
    db_session, sample_service, monkeypatch
):
    user = User(
        name="Pending Integration",
        email="pending@example.com",
        phone="01000000113",
    )
    db_session.add(user)
    db_session.flush()

    wallet = Wallet(user_id=user.user_id)
    db_session.add(wallet)
    db_session.flush()

    db_session.add(
        LedgerEntry(
            wallet_id=wallet.wallet_id,
            entry_type="TopUp",
            bucket="available",
            direction="credit",
            amount=Decimal("1000.00"),
            reason="Test opening balance",
            reference="TEST-PENDING-TOPUP",
        )
    )
    db_session.commit()

    class FakeAdapter:
        async def pay(self, request):
            return {
                "status": "PENDING",
                "message": "Payment is still processing",
            }

    class FakeFactory:
        def create(self, biller_name):
            return FakeAdapter()

    monkeypatch.setattr(
        "app.payments.service.get_biller_factory",
        lambda: FakeFactory(),
    )

    payment = asyncio.run(
        process_payment(
            db=db_session,
            user_id=user.user_id,
            wallet_id=wallet.wallet_id,
            service_id=sample_service.service_id,
            amount=Decimal("100.00"),
            fee=Decimal("5.00"),
            total_amount=Decimal("105.00"),
            idempotency_key="integration-pending-001",
            customer_fields={"meter_number": "123456789"},
        )
    )

    assert payment.status == PaymentStatus.UNKNOWN.value

    wallet_balances = balances(db_session, wallet.wallet_id)

    assert wallet_balances["available"] == Decimal("895.00")
    assert wallet_balances["held"] == Decimal("105.00")


def test_process_payment_timeout_keeps_funds_held(
    db_session, sample_service, monkeypatch
):
    user = User(
        name="Timeout Integration",
        email="timeout@example.com",
        phone="01000000114",
    )
    db_session.add(user)
    db_session.flush()

    wallet = Wallet(user_id=user.user_id)
    db_session.add(wallet)
    db_session.flush()

    db_session.add(
        LedgerEntry(
            wallet_id=wallet.wallet_id,
            entry_type="TopUp",
            bucket="available",
            direction="credit",
            amount=Decimal("1000.00"),
            reason="Test opening balance",
            reference="TEST-TIMEOUT-TOPUP",
        )
    )
    db_session.commit()

    class FakeAdapter:
        async def pay(self, request):
            raise BillerTimeoutError("Simulated biller timeout")

    class FakeFactory:
        def create(self, biller_name):
            return FakeAdapter()

    monkeypatch.setattr(
        "app.payments.service.get_biller_factory",
        lambda: FakeFactory(),
    )

    payment = asyncio.run(
        process_payment(
            db=db_session,
            user_id=user.user_id,
            wallet_id=wallet.wallet_id,
            service_id=sample_service.service_id,
            amount=Decimal("100.00"),
            fee=Decimal("5.00"),
            total_amount=Decimal("105.00"),
            idempotency_key="integration-timeout-001",
            customer_fields={"meter_number": "123456789"},
        )
    )

    assert payment.status == PaymentStatus.UNKNOWN.value

    wallet_balances = balances(db_session, wallet.wallet_id)

    assert wallet_balances["available"] == Decimal("895.00")
    assert wallet_balances["held"] == Decimal("105.00")
