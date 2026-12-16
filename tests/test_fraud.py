from datetime import timedelta
from decimal import Decimal

import pytest

from app.models.accounts import User, Wallet
from app.models.fraud import FraudAttempt
from app.models.payment import Payment
from app.payments.fraud import (
    DAILY_LIMITS,
    DailyLimitCheck,
    FraudCheck,
    FraudContext,
    VelocityCheck,
    build_fraud_chain,
    check_fraud_rules,
    get_cairo_day_utc_range,
)
from app.payments.status import PaymentStatus


@pytest.fixture
def sample_customer(db_session):
    customer = User(
        name="Test Customer",
        email="customer@test.com",
        phone="01000000000",
        role="Customer",
        verification_level="Basic",
        status="Active",
    )

    db_session.add(customer)
    db_session.flush()

    wallet = Wallet(user_id=customer.user_id)
    db_session.add(wallet)
    db_session.flush()

    return customer


def create_payment(
    db_session,
    customer,
    sample_service,
    amount,
    payment_status,
    created_at=None,
):
    payment = Payment(
        user_id=customer.user_id,
        wallet_id=customer.wallet.wallet_id,
        service_id=sample_service.service_id,
        amount=Decimal(str(amount)),
        fee=Decimal("2.50"),
        total_amount=Decimal(str(amount)) + Decimal("2.50"),
        status=payment_status,
        idempotency_key=(
            f"test-{payment_status}-{amount}-{db_session.query(Payment).count()}"
        ),
        request_hash="test-hash",
    )

    if created_at is not None:
        payment.created_at = created_at

    db_session.add(payment)
    db_session.flush()

    return payment


# ---------------------------------------------------------
# CustomerValidationCheck
# ---------------------------------------------------------


def test_customer_validation_accepts_customer(
    db_session,
    sample_customer,
):
    context = FraudContext(
        db=db_session,
        user_id=sample_customer.user_id,
        amount=Decimal("100.00"),
    )

    chain = build_fraud_chain()
    chain.handle(context)

    assert context.user is not None
    assert context.user.user_id == sample_customer.user_id


def test_customer_validation_rejects_nonexistent_customer(db_session):
    context = FraudContext(
        db=db_session,
        user_id=9999,
        amount=Decimal("100.00"),
    )

    chain = build_fraud_chain()

    with pytest.raises(ValueError, match="Customer not found"):
        chain.handle(context)


def test_customer_validation_rejects_agent(db_session):
    agent = User(
        name="Test Agent",
        email="agent@test.com",
        phone="01000000001",
        role="Agent",
        verification_level="Basic",
        status="Active",
    )

    db_session.add(agent)
    db_session.flush()

    context = FraudContext(
        db=db_session,
        user_id=agent.user_id,
        amount=Decimal("100.00"),
    )

    chain = build_fraud_chain()

    with pytest.raises(
        ValueError,
        match="Fraud checks must be applied to the customer",
    ):
        chain.handle(context)


# ---------------------------------------------------------
# VelocityCheck
# ---------------------------------------------------------


def test_velocity_allows_five_attempts(
    db_session,
    sample_customer,
    monkeypatch,
):
    from app.payments import fraud

    fixed_now = fraud.utc_now_naive()

    monkeypatch.setattr(
        fraud,
        "utc_now_naive",
        lambda: fixed_now,
    )

    context = FraudContext(
        db=db_session,
        user_id=sample_customer.user_id,
        amount=Decimal("100.00"),
    )

    velocity_check = VelocityCheck()

    for _ in range(5):
        velocity_check.check(context)

    attempts_count = (
        db_session.query(FraudAttempt)
        .filter(FraudAttempt.user_id == sample_customer.user_id)
        .count()
    )

    assert attempts_count == 5


def test_velocity_rejects_sixth_attempt_and_blocks_customer(
    db_session,
    sample_customer,
    monkeypatch,
):
    from app.payments import fraud

    fixed_now = fraud.utc_now_naive()

    monkeypatch.setattr(
        fraud,
        "utc_now_naive",
        lambda: fixed_now,
    )

    context = FraudContext(
        db=db_session,
        user_id=sample_customer.user_id,
        amount=Decimal("100.00"),
    )

    velocity_check = VelocityCheck()

    for _ in range(5):
        velocity_check.check(context)

    with pytest.raises(
        ValueError,
        match="Customer is blocked for 10 minutes",
    ):
        velocity_check.check(context)

    blocked_attempt = (
        db_session.query(FraudAttempt)
        .filter(
            FraudAttempt.user_id == sample_customer.user_id,
            FraudAttempt.blocked_until.isnot(None),
        )
        .first()
    )

    assert blocked_attempt is not None
    assert blocked_attempt.blocked_until == fixed_now + timedelta(minutes=10)


def test_velocity_rejects_attempts_during_block(
    db_session,
    sample_customer,
    monkeypatch,
):
    from app.payments import fraud

    fixed_now = fraud.utc_now_naive()

    monkeypatch.setattr(
        fraud,
        "utc_now_naive",
        lambda: fixed_now,
    )

    context = FraudContext(
        db=db_session,
        user_id=sample_customer.user_id,
        amount=Decimal("100.00"),
    )

    velocity_check = VelocityCheck()

    for _ in range(5):
        velocity_check.check(context)

    # Sixth attempt triggers the 10-minute block.
    with pytest.raises(
        ValueError,
        match="Customer is blocked for 10 minutes",
    ):
        velocity_check.check(context)

    # The next attempt is rejected because the block is active.
    with pytest.raises(
        ValueError,
        match="Payment attempts are temporarily blocked",
    ):
        velocity_check.check(context)


def test_velocity_allows_attempt_after_old_attempts_expire(
    db_session,
    sample_customer,
    monkeypatch,
):
    from app.payments import fraud

    fixed_now = fraud.utc_now_naive()

    monkeypatch.setattr(
        fraud,
        "utc_now_naive",
        lambda: fixed_now,
    )

    for seconds_ago in (70, 80, 90, 100, 110):
        db_session.add(
            FraudAttempt(
                user_id=sample_customer.user_id,
                attempted_at=fixed_now - timedelta(seconds=seconds_ago),
            )
        )

    db_session.commit()

    context = FraudContext(
        db=db_session,
        user_id=sample_customer.user_id,
        amount=Decimal("100.00"),
    )

    VelocityCheck().check(context)

    recent_attempts = (
        db_session.query(FraudAttempt)
        .filter(
            FraudAttempt.user_id == sample_customer.user_id,
            FraudAttempt.attempted_at >= fixed_now - timedelta(seconds=60),
        )
        .count()
    )

    assert recent_attempts == 1


# ---------------------------------------------------------
# DailyLimitCheck
# ---------------------------------------------------------


def test_basic_customer_can_pay_within_daily_limit(
    db_session,
    sample_customer,
    sample_service,
):
    start_utc, _ = get_cairo_day_utc_range()

    create_payment(
        db_session,
        sample_customer,
        sample_service,
        amount="4900.00",
        payment_status=PaymentStatus.COMPLETED.value,
        created_at=start_utc + timedelta(minutes=1),
    )

    context = FraudContext(
        db=db_session,
        user_id=sample_customer.user_id,
        amount=Decimal("100.00"),
        user=sample_customer,
    )

    DailyLimitCheck().check(context)


def test_basic_customer_cannot_exceed_daily_limit(
    db_session,
    sample_customer,
    sample_service,
):
    start_utc, _ = get_cairo_day_utc_range()

    create_payment(
        db_session,
        sample_customer,
        sample_service,
        amount="4900.00",
        payment_status=PaymentStatus.COMPLETED.value,
        created_at=start_utc + timedelta(minutes=1),
    )

    context = FraudContext(
        db=db_session,
        user_id=sample_customer.user_id,
        amount=Decimal("101.00"),
        user=sample_customer,
    )

    with pytest.raises(ValueError, match="Daily payment limit exceeded"):
        DailyLimitCheck().check(context)


def test_verified_customer_has_higher_daily_limit(
    db_session,
    sample_customer,
    sample_service,
):
    sample_customer.verification_level = "Verified"

    start_utc, _ = get_cairo_day_utc_range()

    create_payment(
        db_session,
        sample_customer,
        sample_service,
        amount="29900.00",
        payment_status=PaymentStatus.COMPLETED.value,
        created_at=start_utc + timedelta(minutes=1),
    )

    context = FraudContext(
        db=db_session,
        user_id=sample_customer.user_id,
        amount=Decimal("100.00"),
        user=sample_customer,
    )

    DailyLimitCheck().check(context)

    assert DAILY_LIMITS["Verified"] == Decimal("30000.00")


@pytest.mark.parametrize(
    "payment_status",
    [
        PaymentStatus.FAILED.value,
        PaymentStatus.UNKNOWN.value,
        PaymentStatus.REFUNDED.value,
        PaymentStatus.REJECTED.value,
    ],
)
def test_non_completed_payments_do_not_count_toward_daily_limit(
    db_session,
    sample_customer,
    sample_service,
    payment_status,
):
    start_utc, _ = get_cairo_day_utc_range()

    create_payment(
        db_session,
        sample_customer,
        sample_service,
        amount="5000.00",
        payment_status=payment_status,
        created_at=start_utc + timedelta(minutes=1),
    )

    context = FraudContext(
        db=db_session,
        user_id=sample_customer.user_id,
        amount=Decimal("5000.00"),
        user=sample_customer,
    )

    DailyLimitCheck().check(context)


def test_daily_limit_excludes_service_fee(
    db_session,
    sample_customer,
    sample_service,
):
    start_utc, _ = get_cairo_day_utc_range()

    create_payment(
        db_session,
        sample_customer,
        sample_service,
        amount="4998.00",
        payment_status=PaymentStatus.COMPLETED.value,
        created_at=start_utc + timedelta(minutes=1),
    )

    context = FraudContext(
        db=db_session,
        user_id=sample_customer.user_id,
        amount=Decimal("2.00"),
        user=sample_customer,
    )

    DailyLimitCheck().check(context)


# ---------------------------------------------------------
# Chain of Responsibility
# ---------------------------------------------------------


def test_chain_stops_when_daily_limit_fails(
    db_session,
    sample_customer,
    sample_service,
):
    start_utc, _ = get_cairo_day_utc_range()

    create_payment(
        db_session,
        sample_customer,
        sample_service,
        amount="5000.00",
        payment_status=PaymentStatus.COMPLETED.value,
        created_at=start_utc + timedelta(minutes=1),
    )

    with pytest.raises(ValueError, match="Daily payment limit exceeded"):
        check_fraud_rules(
            db=db_session,
            user_id=sample_customer.user_id,
            amount=Decimal("1.00"),
        )

    attempts_count = (
        db_session.query(FraudAttempt)
        .filter(FraudAttempt.user_id == sample_customer.user_id)
        .count()
    )

    assert attempts_count == 1


def test_chain_does_not_execute_next_handler_after_rejection():
    execution_order = []

    class FirstCheck(FraudCheck):
        def check(self, context):
            execution_order.append("first")
            raise ValueError("First check rejected the request")

    class SecondCheck(FraudCheck):
        def check(self, context):
            execution_order.append("second")

    first = FirstCheck()
    second = SecondCheck()

    first.set_next(second)

    context = FraudContext(
        db=None,
        user_id=1,
        amount=Decimal("100.00"),
    )

    with pytest.raises(
        ValueError,
        match="First check rejected the request",
    ):
        first.handle(context)

    assert execution_order == ["first"]
