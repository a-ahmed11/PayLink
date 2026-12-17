import asyncio
from decimal import Decimal

import pytest

from app.models.accounts import User, Wallet
from app.models.payment import Payment
from app.payments import retry_worker
from app.payments.status import PaymentStatus


def create_payment(db_session, sample_service, status, with_agent=False):
    customer = User(
        name="Recovery Customer",
        email="recovery-customer@example.com",
        phone="01000000001",
    )
    db_session.add(customer)
    db_session.flush()

    wallet = Wallet(user_id=customer.user_id)
    db_session.add(wallet)
    db_session.flush()

    agent_id = None

    if with_agent:
        agent = User(
            name="Recovery Agent",
            email="recovery-agent@example.com",
            phone="01000000002",
        )
        db_session.add(agent)
        db_session.flush()
        agent_id = agent.user_id

    payment = Payment(
        user_id=customer.user_id,
        wallet_id=wallet.wallet_id,
        service_id=sample_service.service_id,
        amount=Decimal("100.00"),
        fee=Decimal("2.50"),
        total_amount=Decimal("102.50"),
        status=status.value,
        idempotency_key=f"recovery-{status.value}-{customer.user_id}",
        request_hash="b" * 64,
        agent_id=agent_id,
    )

    db_session.add(payment)
    db_session.commit()
    return payment.payment_id


@pytest.fixture
def use_test_session(monkeypatch, db_session):
    monkeypatch.setattr(retry_worker, "SessionLocal", lambda: db_session)


def test_failed_payment_retries_release_after_first_failure(
    db_session, sample_service, monkeypatch, use_test_session
):
    payment_id = create_payment(db_session, sample_service, PaymentStatus.FAILED)
    release_calls = []
    successful_releases = []

    def fake_release(**kwargs):
        release_calls.append(kwargs)
        if len(release_calls) == 1:
            raise RuntimeError("Temporary wallet database failure")
        reference = kwargs["reference"]
        if reference not in successful_releases:
            successful_releases.append(reference)

    monkeypatch.setattr(retry_worker, "release_funds", fake_release)

    async def fake_publish(*args, **kwargs):
        return None

    monkeypatch.setattr(retry_worker.event_bus, "publish", fake_publish)

    asyncio.run(retry_worker.run_due_unknown_payment_retries())
    payment = db_session.get(Payment, payment_id)

    assert payment.status == PaymentStatus.FAILED.value
    assert len(release_calls) == 1

    asyncio.run(retry_worker.run_due_unknown_payment_retries())
    payment = db_session.get(Payment, payment_id)

    assert payment.status == PaymentStatus.REFUNDED.value
    assert len(release_calls) == 2
    assert len(successful_releases) == 1

    asyncio.run(retry_worker.run_due_unknown_payment_retries())
    assert len(release_calls) == 2
    assert len(successful_releases) == 1


def test_completed_payment_retries_commission_without_capture(
    db_session, sample_service, monkeypatch, use_test_session
):
    payment_id = create_payment(
        db_session,
        sample_service,
        PaymentStatus.COMPLETED,
        with_agent=True,
    )
    commission_calls = []
    ledger_references = set()
    captures = []

    def fake_commission(db, payment):
        reference = f"COMMISSION-{payment.payment_id}"
        commission_calls.append(reference)
        if len(commission_calls) == 1:
            raise RuntimeError("Temporary commission database failure")
        ledger_references.add(reference)

    def fake_capture(**kwargs):
        captures.append(kwargs)

    monkeypatch.setattr(retry_worker, "credit_agent_commission", fake_commission)
    monkeypatch.setattr(retry_worker, "capture_funds", fake_capture)

    asyncio.run(retry_worker.run_due_unknown_payment_retries())
    payment = db_session.get(Payment, payment_id)

    assert payment.status == PaymentStatus.COMPLETED.value
    assert len(commission_calls) == 1
    assert len(ledger_references) == 0
    assert captures == []

    asyncio.run(retry_worker.run_due_unknown_payment_retries())
    payment = db_session.get(Payment, payment_id)

    assert payment.status == PaymentStatus.COMPLETED.value
    assert len(commission_calls) == 2
    assert len(ledger_references) == 1
    assert captures == []

    asyncio.run(retry_worker.run_due_unknown_payment_retries())
    assert len(commission_calls) == 3
    assert len(ledger_references) == 1
    assert captures == []


def test_failed_payment_is_not_refunded_when_release_keeps_failing(
    db_session, sample_service, monkeypatch, use_test_session
):
    payment_id = create_payment(db_session, sample_service, PaymentStatus.FAILED)

    def failing_release(**kwargs):
        raise RuntimeError("Wallet unavailable")

    monkeypatch.setattr(retry_worker, "release_funds", failing_release)

    asyncio.run(retry_worker.run_due_unknown_payment_retries())
    payment = db_session.get(Payment, payment_id)

    assert payment.status == PaymentStatus.FAILED.value


def test_completed_payment_without_agent_does_not_attempt_commission(
    db_session, sample_service, monkeypatch, use_test_session
):
    payment_id = create_payment(
        db_session,
        sample_service,
        PaymentStatus.COMPLETED,
        with_agent=False,
    )
    commission_calls = []

    def fake_commission(db, payment):
        commission_calls.append(payment.payment_id)

    monkeypatch.setattr(retry_worker, "credit_agent_commission", fake_commission)

    asyncio.run(retry_worker.run_due_unknown_payment_retries())
    payment = db_session.get(Payment, payment_id)

    assert payment.status == PaymentStatus.COMPLETED.value
    assert commission_calls == []
