import asyncio
from datetime import datetime, timedelta, timezone
from decimal import Decimal

import pytest

from app.models.accounts import User, Wallet
from app.models.payment import Payment
from app.models.payment_history import PaymentStatusHistory
from app.models.payment_retry import PaymentRetryAttempt
from app.payments import retry_worker
from app.payments.status import PaymentStatus


def create_unknown_payment(db_session, sample_service, unknown_since):
    """Create a customer, wallet, and payment already in Unknown status."""
    user = User(
        name="Retry Test User",
        email="retry-test@example.com",
        phone="01000000000",
    )
    db_session.add(user)
    db_session.flush()

    wallet = Wallet(user_id=user.user_id)
    db_session.add(wallet)
    db_session.flush()

    payment = Payment(
        user_id=user.user_id,
        wallet_id=wallet.wallet_id,
        service_id=sample_service.service_id,
        amount=Decimal("100.00"),
        fee=Decimal("2.50"),
        total_amount=Decimal("102.50"),
        status=PaymentStatus.UNKNOWN.value,
        idempotency_key="retry-test-key",
        request_hash="a" * 64,
    )
    db_session.add(payment)
    db_session.flush()

    payment_id = payment.payment_id

    history = PaymentStatusHistory(
        payment_id=payment_id,
        old_status=PaymentStatus.SENT_TO_BILLER.value,
        new_status=PaymentStatus.UNKNOWN.value,
        changed_at=unknown_since,
        reason="Biller request timed out",
    )
    db_session.add(history)
    db_session.commit()

    return payment_id


class FakeQueryCommand:
    """Fake status query command; it never submits a payment."""

    responses = []
    calls = []

    def __init__(self, factory, biller_name, payment_reference):
        self.biller_name = biller_name
        self.payment_reference = payment_reference

    async def execute(self):
        self.calls.append(self.payment_reference)

        if not self.responses:
            return {"status": "PENDING", "message": "Still processing"}

        return self.responses.pop(0)


@pytest.fixture
def fake_query_command(monkeypatch):
    FakeQueryCommand.responses = []
    FakeQueryCommand.calls = []

    monkeypatch.setattr(
        retry_worker,
        "QueryBillerStatusCommand",
        FakeQueryCommand,
    )
    monkeypatch.setattr(
        retry_worker,
        "get_biller_factory",
        lambda: object(),
    )

    return FakeQueryCommand


@pytest.fixture
def use_test_session(monkeypatch, db_session):
    monkeypatch.setattr(
        retry_worker,
        "SessionLocal",
        lambda: db_session,
    )


def test_retry_worker_does_not_query_before_first_minute(
    db_session,
    sample_service,
    fake_query_command,
    use_test_session,
):
    unknown_since = datetime(2026, 12, 17, 10, 0, tzinfo=timezone.utc)

    create_unknown_payment(
        db_session,
        sample_service,
        unknown_since,
    )

    result = asyncio.run(
        retry_worker.run_due_unknown_payment_retries(
            now=unknown_since + timedelta(seconds=59)
        )
    )

    assert result == 0
    assert FakeQueryCommand.calls == []
    assert db_session.query(PaymentRetryAttempt).count() == 0


def test_retry_worker_runs_retries_at_one_five_and_fifteen_minutes(
    db_session,
    sample_service,
    fake_query_command,
    use_test_session,
):
    unknown_since = datetime(2026, 12, 17, 10, 0, tzinfo=timezone.utc)

    payment_id = create_unknown_payment(
        db_session,
        sample_service,
        unknown_since,
    )

    retry_times = [
        unknown_since + timedelta(minutes=1),
        unknown_since + timedelta(minutes=5),
        unknown_since + timedelta(minutes=15),
    ]

    for retry_time in retry_times:
        claimed = asyncio.run(
            retry_worker.run_due_unknown_payment_retries(now=retry_time)
        )
        assert claimed == 1

    assert FakeQueryCommand.calls == [
        str(payment_id),
        str(payment_id),
        str(payment_id),
    ]

    attempts = (
        db_session.query(PaymentRetryAttempt)
        .filter(PaymentRetryAttempt.payment_id == payment_id)
        .order_by(PaymentRetryAttempt.attempt_number)
        .all()
    )

    assert len(attempts) == 3
    assert [attempt.attempt_number for attempt in attempts] == [1, 2, 3]
    assert all(attempt.outcome == "PENDING" for attempt in attempts)


def test_retry_worker_does_not_repeat_same_attempt(
    db_session,
    sample_service,
    fake_query_command,
    use_test_session,
):
    unknown_since = datetime(2026, 12, 17, 10, 0, tzinfo=timezone.utc)

    payment_id = create_unknown_payment(
        db_session,
        sample_service,
        unknown_since,
    )

    first_retry_time = unknown_since + timedelta(minutes=1)

    first_result = asyncio.run(
        retry_worker.run_due_unknown_payment_retries(now=first_retry_time)
    )
    second_result = asyncio.run(
        retry_worker.run_due_unknown_payment_retries(now=first_retry_time)
    )

    assert first_result == 1
    assert second_result == 0
    assert len(FakeQueryCommand.calls) == 1

    attempts = (
        db_session.query(PaymentRetryAttempt)
        .filter(PaymentRetryAttempt.payment_id == payment_id)
        .all()
    )
    assert len(attempts) == 1


def test_retry_worker_stops_after_three_attempts(
    db_session,
    sample_service,
    fake_query_command,
    use_test_session,
):
    unknown_since = datetime(2026, 12, 17, 10, 0, tzinfo=timezone.utc)

    payment_id = create_unknown_payment(
        db_session,
        sample_service,
        unknown_since,
    )

    for minute in (1, 5, 15, 20):
        asyncio.run(
            retry_worker.run_due_unknown_payment_retries(
                now=unknown_since + timedelta(minutes=minute)
            )
        )

    assert len(FakeQueryCommand.calls) == 3

    attempts = (
        db_session.query(PaymentRetryAttempt)
        .filter(PaymentRetryAttempt.payment_id == payment_id)
        .count()
    )
    assert attempts == 3


def test_apply_success_captures_funds_and_completes_payment(
    db_session,
    sample_service,
    monkeypatch,
):
    payment_id = create_unknown_payment(
        db_session,
        sample_service,
        datetime.now(timezone.utc),
    )
    payment = db_session.get(Payment, payment_id)

    captured = []
    commissions = []
    events = []

    def fake_capture(**kwargs):
        captured.append(kwargs)

    def fake_transition(db, target_payment, new_status, reason):
        target_payment.status = new_status.value

    def fake_commission(db, target_payment):
        commissions.append(target_payment.payment_id)

    async def fake_publish(event_type, payload):
        events.append((event_type, payload))

    monkeypatch.setattr(retry_worker, "capture_funds", fake_capture)
    monkeypatch.setattr(retry_worker, "transition_payment", fake_transition)
    monkeypatch.setattr(
        retry_worker,
        "credit_agent_commission",
        fake_commission,
    )
    monkeypatch.setattr(retry_worker.event_bus, "publish", fake_publish)

    result = asyncio.run(
        retry_worker._apply_result(
            db_session,
            payment,
            "SUCCESS",
            "Payment confirmed",
        )
    )

    assert result == "SUCCESS"
    assert payment.status == PaymentStatus.COMPLETED.value
    assert len(captured) == 1
    assert captured[0]["amount"] == payment.total_amount
    assert commissions == [payment_id]
    assert len(events) == 1
    assert events[0][0] == "payment.completed"


def test_apply_failed_releases_funds_and_refunds_payment(
    db_session,
    sample_service,
    monkeypatch,
):
    payment_id = create_unknown_payment(
        db_session,
        sample_service,
        datetime.now(timezone.utc),
    )
    payment = db_session.get(Payment, payment_id)

    released = []
    transitions = []
    events = []

    def fake_release(**kwargs):
        released.append(kwargs)

    def fake_transition(db, target_payment, new_status, reason):
        target_payment.status = new_status.value
        transitions.append(new_status.value)

    async def fake_publish(event_type, payload):
        events.append(event_type)

    monkeypatch.setattr(retry_worker, "release_funds", fake_release)
    monkeypatch.setattr(retry_worker, "transition_payment", fake_transition)
    monkeypatch.setattr(retry_worker.event_bus, "publish", fake_publish)

    result = asyncio.run(
        retry_worker._apply_result(
            db_session,
            payment,
            "FAILED",
            "Biller rejected payment",
        )
    )

    assert result == "FAILED"
    assert transitions == [
        PaymentStatus.FAILED.value,
        PaymentStatus.REFUNDED.value,
    ]
    assert payment.status == PaymentStatus.REFUNDED.value
    assert len(released) == 1
    assert released[0]["amount"] == payment.total_amount
    assert events == ["payment.failed"]


@pytest.mark.parametrize(
    "status",
    ["PENDING", "UNKNOWN", "SENT_TO_BILLER"],
)
def test_apply_pending_keeps_payment_unknown_and_funds_held(
    db_session,
    sample_service,
    status,
):
    payment_id = create_unknown_payment(
        db_session,
        sample_service,
        datetime.now(timezone.utc),
    )
    payment = db_session.get(Payment, payment_id)

    result = asyncio.run(
        retry_worker._apply_result(
            db_session,
            payment,
            status,
            "Biller has not confirmed the payment",
        )
    )

    assert result == "PENDING"
    assert payment.status == PaymentStatus.UNKNOWN.value


def test_apply_result_skips_payment_already_processed(
    db_session,
    sample_service,
):
    payment_id = create_unknown_payment(
        db_session,
        sample_service,
        datetime.now(timezone.utc),
    )
    payment = db_session.get(Payment, payment_id)

    payment.status = PaymentStatus.COMPLETED.value
    db_session.commit()

    result = asyncio.run(
        retry_worker._apply_result(
            db_session,
            payment,
            "SUCCESS",
            "Duplicate result",
        )
    )

    assert result == "SKIPPED_TERMINAL"
    assert payment.status == PaymentStatus.COMPLETED.value
