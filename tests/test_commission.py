import asyncio
from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal
from threading import Barrier

import pytest
from sqlalchemy import create_engine
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import sessionmaker

from app.database import Base
from app.models.accounts import LedgerEntry, User, Wallet
from app.models.catalog import Biller, BillerService
from app.models.payment import Payment
from app.payments.commission import (
    AGENT_COMMISSION_STRATEGY,
    PercentageCommissionStrategy,
    credit_agent_commission,
    validate_agent,
)
from app.payments.service import process_payment


@pytest.fixture
def commission_context(db_session, sample_service):
    customer = User(
        name="Commission Customer",
        email="commission.customer@example.com",
        phone="01000000201",
        role="Customer",
        status="Active",
    )

    agent = User(
        name="Commission Agent",
        email="commission.agent@example.com",
        phone="01000000202",
        role="Agent",
        status="Active",
    )

    db_session.add_all([customer, agent])
    db_session.flush()

    customer_wallet = Wallet(user_id=customer.user_id)
    agent_wallet = Wallet(user_id=agent.user_id)

    db_session.add_all([customer_wallet, agent_wallet])
    db_session.flush()

    payment = Payment(
        user_id=customer.user_id,
        agent_id=agent.user_id,
        wallet_id=customer_wallet.wallet_id,
        service_id=sample_service.service_id,
        amount=Decimal("100.00"),
        fee=Decimal("10.00"),
        total_amount=Decimal("110.00"),
        status="Completed",
        idempotency_key="commission-test-key",
        request_hash="commission-test-hash",
    )

    db_session.add(payment)
    db_session.commit()
    db_session.refresh(payment)

    return {
        "customer": customer,
        "agent": agent,
        "customer_wallet": customer_wallet,
        "agent_wallet": agent_wallet,
        "payment": payment,
    }


def test_commission_strategy_calculates_40_percent():
    commission = AGENT_COMMISSION_STRATEGY.calculate(Decimal("10.00"))

    assert commission == Decimal("4.00")


def test_commission_strategy_rounds_half_up():
    strategy = PercentageCommissionStrategy(Decimal("40"))

    commission = strategy.calculate(Decimal("1.125"))

    assert commission == Decimal("0.45")


@pytest.mark.parametrize(
    "percentage",
    [
        Decimal("-1"),
        Decimal("100.01"),
    ],
)
def test_commission_strategy_rejects_invalid_percentage(percentage):
    with pytest.raises(ValueError, match="between 0 and 100"):
        PercentageCommissionStrategy(percentage)


def test_commission_strategy_rejects_negative_service_fee():
    with pytest.raises(ValueError, match="cannot be negative"):
        AGENT_COMMISSION_STRATEGY.calculate(Decimal("-1.00"))


def test_credit_agent_commission_creates_ledger_entry(db_session, commission_context):
    payment = commission_context["payment"]
    agent_wallet = commission_context["agent_wallet"]

    entry = credit_agent_commission(db_session, payment)

    assert entry is not None
    assert entry.wallet_id == agent_wallet.wallet_id
    assert entry.entry_type == "Commission"
    assert entry.bucket == "available"
    assert entry.direction == "credit"
    assert entry.amount == Decimal("4.00")
    assert entry.reference == f"COMMISSION-{payment.payment_id}"


def test_credit_agent_commission_does_not_duplicate_entry(
    db_session, commission_context
):
    payment = commission_context["payment"]

    first_entry = credit_agent_commission(db_session, payment)
    second_entry = credit_agent_commission(db_session, payment)

    assert first_entry.ledger_entry_id == second_entry.ledger_entry_id

    count = (
        db_session.query(LedgerEntry)
        .filter_by(reference=f"COMMISSION-{payment.payment_id}")
        .count()
    )

    assert count == 1


def test_credit_agent_commission_returns_none_without_agent(
    db_session, commission_context
):
    payment = commission_context["payment"]
    payment.agent_id = None
    db_session.commit()

    result = credit_agent_commission(db_session, payment)

    assert result is None


def test_credit_agent_commission_rejects_non_completed_payment(
    db_session, commission_context
):
    payment = commission_context["payment"]
    payment.status = "Failed"
    db_session.commit()

    with pytest.raises(ValueError, match="only be credited"):
        credit_agent_commission(db_session, payment)


def test_validate_agent_returns_active_agent(db_session, commission_context):
    agent = commission_context["agent"]

    result = validate_agent(db_session, agent.user_id)

    assert result.user_id == agent.user_id
    assert result.role == "Agent"
    assert result.status == "Active"


def test_validate_agent_returns_none_when_agent_id_is_none(db_session):
    assert validate_agent(db_session, None) is None


def test_validate_agent_rejects_missing_agent(db_session):
    with pytest.raises(ValueError, match="Agent not found"):
        validate_agent(db_session, 999999)


def test_validate_agent_rejects_non_agent_user(db_session, commission_context):
    customer = commission_context["customer"]

    with pytest.raises(ValueError, match="not an agent"):
        validate_agent(db_session, customer.user_id)


def test_validate_agent_rejects_inactive_agent(db_session, commission_context):
    agent = commission_context["agent"]
    agent.status = "Inactive"
    db_session.commit()

    with pytest.raises(ValueError, match="not active"):
        validate_agent(db_session, agent.user_id)


def test_validate_agent_rejects_agent_without_wallet(db_session, commission_context):
    agent = commission_context["agent"]
    agent_wallet = commission_context["agent_wallet"]

    db_session.delete(agent_wallet)
    db_session.commit()

    with pytest.raises(ValueError, match="wallet not found"):
        validate_agent(db_session, agent.user_id)


@pytest.fixture
def payment_flow_context(db_session, sample_service):
    customer = User(
        name="Flow Customer",
        email="flow.customer@example.com",
        phone="01000000301",
        role="Customer",
        status="Active",
    )

    agent = User(
        name="Flow Agent",
        email="flow.agent@example.com",
        phone="01000000302",
        role="Agent",
        status="Active",
    )

    db_session.add_all([customer, agent])
    db_session.flush()

    customer_wallet = Wallet(user_id=customer.user_id)
    agent_wallet = Wallet(user_id=agent.user_id)

    db_session.add_all([customer_wallet, agent_wallet])
    db_session.flush()

    db_session.add(
        LedgerEntry(
            wallet_id=customer_wallet.wallet_id,
            entry_type="TopUp",
            bucket="available",
            direction="credit",
            amount=Decimal("1000.00"),
            reason="Opening test balance",
            reference="FLOW-TEST-TOPUP",
        )
    )
    db_session.commit()

    return {
        "customer": customer,
        "agent": agent,
        "customer_wallet": customer_wallet,
        "agent_wallet": agent_wallet,
        "service": sample_service,
    }


def run_payment(
    db_session,
    context,
    monkeypatch,
    biller_status,
    agent_id,
):
    class FakeAdapter:
        async def pay(self, request):
            return {
                "status": biller_status,
                "message": "Test biller response",
            }

    class FakeFactory:
        def create(self, biller_name):
            return FakeAdapter()

    monkeypatch.setattr(
        "app.payments.service.get_biller_factory",
        lambda: FakeFactory(),
    )

    return asyncio.run(
        process_payment(
            db=db_session,
            user_id=context["customer"].user_id,
            wallet_id=context["customer_wallet"].wallet_id,
            service_id=context["service"].service_id,
            amount=Decimal("100.00"),
            fee=Decimal("5.00"),
            total_amount=Decimal("105.00"),
            idempotency_key=f"flow-{biller_status}-{agent_id}",
            customer_fields={"meter_number": "123456789"},
            agent_id=agent_id,
        )
    )


def test_process_payment_success_credits_agent_commission(
    db_session, payment_flow_context, monkeypatch
):
    context = payment_flow_context

    payment = run_payment(
        db_session,
        context,
        monkeypatch,
        biller_status="SUCCESS",
        agent_id=context["agent"].user_id,
    )

    assert payment.status == "Completed"

    commission_entry = (
        db_session.query(LedgerEntry)
        .filter_by(
            wallet_id=context["agent_wallet"].wallet_id,
            entry_type="Commission",
            reference=f"COMMISSION-{payment.payment_id}",
        )
        .first()
    )

    assert commission_entry is not None
    assert commission_entry.amount == Decimal("2.00")
    assert commission_entry.bucket == "available"
    assert commission_entry.direction == "credit"


def test_process_payment_failure_does_not_credit_agent_commission(
    db_session, payment_flow_context, monkeypatch
):
    context = payment_flow_context

    payment = run_payment(
        db_session,
        context,
        monkeypatch,
        biller_status="FAILED",
        agent_id=context["agent"].user_id,
    )

    assert payment.status == "Refunded"

    commission_count = (
        db_session.query(LedgerEntry)
        .filter_by(
            wallet_id=context["agent_wallet"].wallet_id,
            entry_type="Commission",
        )
        .count()
    )

    assert commission_count == 0


def test_process_payment_without_agent_does_not_create_commission(
    db_session, payment_flow_context, monkeypatch
):
    context = payment_flow_context

    payment = run_payment(
        db_session,
        context,
        monkeypatch,
        biller_status="SUCCESS",
        agent_id=None,
    )

    assert payment.status == "Completed"

    commission_count = (
        db_session.query(LedgerEntry).filter_by(entry_type="Commission").count()
    )

    assert commission_count == 0


def test_process_payment_retries_commission_after_credit_failure(
    db_session, payment_flow_context, monkeypatch
):
    context = payment_flow_context

    from app.payments.commission import credit_agent_commission as real_credit

    calls = 0

    def failing_once(db, payment):
        nonlocal calls
        calls += 1

        if calls == 1:
            raise RuntimeError("Simulated commission database failure")

        return real_credit(db, payment)

    monkeypatch.setattr(
        "app.payments.service.credit_agent_commission",
        failing_once,
    )

    # First attempt: payment completes, but commission credit fails.
    with pytest.raises(RuntimeError, match="commission database failure"):
        run_payment(
            db_session,
            context,
            monkeypatch,
            biller_status="SUCCESS",
            agent_id=context["agent"].user_id,
        )

    # Payment must remain completed.
    payment = (
        db_session.query(Payment)
        .filter_by(idempotency_key=f"flow-SUCCESS-{context['agent'].user_id}")
        .first()
    )

    assert payment.status == "Completed"

    # Retry with the same idempotency key.
    retried_payment = run_payment(
        db_session,
        context,
        monkeypatch,
        biller_status="SUCCESS",
        agent_id=context["agent"].user_id,
    )

    assert retried_payment.payment_id == payment.payment_id
    assert calls == 2

    commission_count = (
        db_session.query(LedgerEntry)
        .filter_by(
            wallet_id=context["agent_wallet"].wallet_id,
            reference=f"COMMISSION-{payment.payment_id}",
        )
        .count()
    )

    assert commission_count == 1


def test_database_rejects_duplicate_commission(db_session, commission_context):
    payment = commission_context["payment"]
    agent_wallet = commission_context["agent_wallet"]
    reference = f"COMMISSION-{payment.payment_id}"

    first_entry = LedgerEntry(
        wallet_id=agent_wallet.wallet_id,
        entry_type="Commission",
        bucket="available",
        direction="credit",
        amount=Decimal("4.00"),
        reason="First commission",
        reference=reference,
    )

    db_session.add(first_entry)
    db_session.commit()

    duplicate_entry = LedgerEntry(
        wallet_id=agent_wallet.wallet_id,
        entry_type="Commission",
        bucket="available",
        direction="credit",
        amount=Decimal("4.00"),
        reason="Duplicate commission",
        reference=reference,
    )

    db_session.add(duplicate_entry)

    with pytest.raises(IntegrityError):
        db_session.commit()

    db_session.rollback()

    count = (
        db_session.query(LedgerEntry)
        .filter_by(
            wallet_id=agent_wallet.wallet_id,
            entry_type="Commission",
            reference=reference,
        )
        .count()
    )

    assert count == 1


def test_credit_agent_commission_recovers_from_integrity_error(
    db_session, commission_context, monkeypatch
):
    payment = commission_context["payment"]
    agent_wallet = commission_context["agent_wallet"]
    reference = f"COMMISSION-{payment.payment_id}"

    original_commit = db_session.commit

    def simulate_concurrent_insert():
        # Simulate another request inserting the same commission first.
        db_session.rollback()

        competing_entry = LedgerEntry(
            wallet_id=agent_wallet.wallet_id,
            entry_type="Commission",
            bucket="available",
            direction="credit",
            amount=Decimal("4.00"),
            reason="Commission inserted by another request",
            reference=reference,
        )

        db_session.add(competing_entry)
        original_commit()

        # Simulate the unique constraint rejecting our insert.
        raise IntegrityError(
            "INSERT INTO ledger_entries",
            {},
            Exception("Duplicate commission"),
        )

    monkeypatch.setattr(
        db_session,
        "commit",
        simulate_concurrent_insert,
    )

    entry = credit_agent_commission(db_session, payment)

    assert entry is not None
    assert entry.reference == reference
    assert entry.amount == Decimal("4.00")

    count = (
        db_session.query(LedgerEntry)
        .filter_by(
            wallet_id=agent_wallet.wallet_id,
            entry_type="Commission",
            reference=reference,
        )
        .count()
    )

    assert count == 1


def test_concurrent_sessions_do_not_duplicate_commission(tmp_path):
    database_path = tmp_path / "commission_concurrency.db"

    test_engine = create_engine(
        f"sqlite:///{database_path.as_posix()}",
        connect_args={
            "check_same_thread": False,
            "timeout": 15,
        },
    )

    Base.metadata.create_all(bind=test_engine)

    TestingSessionLocal = sessionmaker(
        autocommit=False,
        autoflush=False,
        bind=test_engine,
    )

    try:
        # Create test data.
        with TestingSessionLocal() as db:
            customer = User(
                name="Concurrent Customer",
                email="concurrent.customer@example.com",
                phone="01000000901",
                role="Customer",
                status="Active",
            )

            agent = User(
                name="Concurrent Agent",
                email="concurrent.agent@example.com",
                phone="01000000902",
                role="Agent",
                status="Active",
            )

            db.add_all([customer, agent])
            db.flush()

            customer_wallet = Wallet(user_id=customer.user_id)
            agent_wallet = Wallet(user_id=agent.user_id)

            db.add_all([customer_wallet, agent_wallet])
            db.flush()

            biller = Biller(name="ConcurrentTestBiller")
            db.add(biller)
            db.flush()

            service = BillerService(
                biller_id=biller.biller_id,
                name="ConcurrentTestService",
                service_type="Electricity",
            )
            db.add(service)
            db.flush()

            payment = Payment(
                user_id=customer.user_id,
                agent_id=agent.user_id,
                wallet_id=customer_wallet.wallet_id,
                service_id=service.service_id,
                amount=Decimal("100.00"),
                fee=Decimal("10.00"),
                total_amount=Decimal("110.00"),
                status="Completed",
                idempotency_key="concurrent-commission-key",
                request_hash="concurrent-commission-hash",
            )

            db.add(payment)
            db.commit()

            payment_id = payment.payment_id
            agent_wallet_id = agent_wallet.wallet_id

        # Start two independent sessions at approximately the same time.
        barrier = Barrier(2)

        def credit_from_independent_session():
            with TestingSessionLocal() as db:
                barrier.wait(timeout=10)

                payment = (
                    db.query(Payment).filter(Payment.payment_id == payment_id).one()
                )

                entry = credit_agent_commission(db, payment)

                return entry.ledger_entry_id

        with ThreadPoolExecutor(max_workers=2) as executor:
            future_one = executor.submit(credit_from_independent_session)
            future_two = executor.submit(credit_from_independent_session)

            result_one = future_one.result(timeout=20)
            result_two = future_two.result(timeout=20)

        # Both sessions must return the same commission entry.
        assert result_one == result_two

        # Verify the database contains exactly one commission.
        with TestingSessionLocal() as db:
            commission_count = (
                db.query(LedgerEntry)
                .filter_by(
                    wallet_id=agent_wallet_id,
                    entry_type="Commission",
                    reference=f"COMMISSION-{payment_id}",
                )
                .count()
            )

            assert commission_count == 1

    finally:
        Base.metadata.drop_all(bind=test_engine)
        test_engine.dispose()
