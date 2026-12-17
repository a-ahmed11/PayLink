import asyncio
from decimal import Decimal

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.database import Base
from app.models.accounts import LedgerEntry, User, Wallet
from app.models.catalog import Biller, BillerService
from app.models.payment import Payment
from app.models.payment_history import PaymentStatusHistory
from app.payments import callback_consumer as consumer_module


@pytest.fixture
def setup_consumer(monkeypatch):
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(bind=engine)

    factory = sessionmaker(
        autocommit=False,
        autoflush=False,
        bind=engine,
    )

    db = factory()

    customer = User(
        name="Customer",
        email="customer@example.com",
        phone="01000000001",
        role="Customer",
    )
    agent = User(
        name="Agent",
        email="agent@example.com",
        phone="01000000002",
        role="Agent",
    )

    db.add_all([customer, agent])
    db.flush()

    customer_wallet = Wallet(user_id=customer.user_id)
    agent_wallet = Wallet(user_id=agent.user_id)

    db.add_all([customer_wallet, agent_wallet])
    db.flush()

    biller = Biller(
        name="TopUpNet",
        integration_type="REST_JSON",
    )
    db.add(biller)
    db.flush()

    service = BillerService(
        biller_id=biller.biller_id,
        name="Mobile",
        service_type="mobile",
    )
    db.add(service)
    db.flush()

    payment = Payment(
        user_id=customer.user_id,
        wallet_id=customer_wallet.wallet_id,
        service_id=service.service_id,
        amount=Decimal("100.00"),
        fee=Decimal("2.50"),
        total_amount=Decimal("102.50"),
        status="Unknown",
        idempotency_key="consumer-test-key",
        request_hash="consumer-test-hash",
        agent_id=agent.user_id,
    )
    db.add(payment)

    db.add(
        LedgerEntry(
            wallet_id=customer_wallet.wallet_id,
            entry_type="TopUp",
            bucket="available",
            direction="credit",
            amount=Decimal("500.00"),
            reason="Test funding",
            reference="TEST-TOPUP",
        )
    )

    db.commit()
    payment_id = payment.payment_id
    customer_wallet_id = customer_wallet.wallet_id
    agent_wallet_id = agent_wallet.wallet_id

    db.close()

    # Create the hold before processing the callback.
    from app.wallet.service import hold_funds

    db = factory()
    hold_funds(
        db,
        customer_wallet_id,
        Decimal("102.50"),
        str(payment_id),
    )
    db.close()

    async def capture_publish(event_name, payload):
        return 1

    monkeypatch.setattr(
        consumer_module,
        "SessionLocal",
        factory,
    )
    monkeypatch.setattr(
        consumer_module.topupnet_callback_consumer.event_bus,
        "publish",
        capture_publish,
    )

    yield {
        "factory": factory,
        "engine": engine,
        "payment_id": payment_id,
        "customer_wallet_id": customer_wallet_id,
        "agent_wallet_id": agent_wallet_id,
        "consumer": consumer_module.topupnet_callback_consumer,
    }

    engine.dispose()


def test_success_callback_captures_funds_and_credits_commission(
    setup_consumer,
):
    data = setup_consumer

    asyncio.run(
        data["consumer"].handle(
            {
                "payment_reference": str(data["payment_id"]),
                "outcome": "SUCCESS",
            }
        )
    )

    db = data["factory"]()
    try:
        payment = db.get(Payment, data["payment_id"])

        assert payment.status == "Completed"

        customer_entries = (
            db.query(LedgerEntry)
            .filter(
                LedgerEntry.wallet_id == data["customer_wallet_id"],
                LedgerEntry.reference == str(data["payment_id"]),
            )
            .all()
        )

        assert sum(entry.entry_type == "Capture" for entry in customer_entries) == 1

        commission = (
            db.query(LedgerEntry)
            .filter(
                LedgerEntry.wallet_id == data["agent_wallet_id"],
                LedgerEntry.entry_type == "Commission",
                LedgerEntry.reference == f"COMMISSION-{data['payment_id']}",
            )
            .one()
        )

        assert commission.amount == Decimal("1.00")

    finally:
        db.close()


def test_failed_callback_releases_funds_and_refunds_payment(
    setup_consumer,
):
    data = setup_consumer

    asyncio.run(
        data["consumer"].handle(
            {
                "payment_reference": str(data["payment_id"]),
                "outcome": "FAILED",
                "reason": "Biller rejected payment",
            }
        )
    )

    db = data["factory"]()
    try:
        payment = db.get(Payment, data["payment_id"])

        assert payment.status == "Refunded"

        history = (
            db.query(PaymentStatusHistory)
            .filter(PaymentStatusHistory.payment_id == data["payment_id"])
            .order_by(PaymentStatusHistory.history_id)
            .all()
        )

        assert [item.new_status for item in history] == [
            "Failed",
            "Refunded",
        ]

        release_entries = (
            db.query(LedgerEntry)
            .filter(
                LedgerEntry.wallet_id == data["customer_wallet_id"],
                LedgerEntry.entry_type == "Release",
                LedgerEntry.reference == str(data["payment_id"]),
            )
            .all()
        )

        assert len(release_entries) == 2

    finally:
        db.close()


def test_duplicate_success_callback_does_not_capture_or_credit_twice(
    setup_consumer,
):
    data = setup_consumer

    payload = {
        "payment_reference": str(data["payment_id"]),
        "outcome": "SUCCESS",
    }

    asyncio.run(data["consumer"].handle(payload))
    asyncio.run(data["consumer"].handle(payload))

    db = data["factory"]()
    try:
        captures = (
            db.query(LedgerEntry)
            .filter(
                LedgerEntry.wallet_id == data["customer_wallet_id"],
                LedgerEntry.entry_type == "Capture",
                LedgerEntry.reference == str(data["payment_id"]),
            )
            .count()
        )

        commissions = (
            db.query(LedgerEntry)
            .filter(
                LedgerEntry.wallet_id == data["agent_wallet_id"],
                LedgerEntry.entry_type == "Commission",
                LedgerEntry.reference == f"COMMISSION-{data['payment_id']}",
            )
            .count()
        )

        assert captures == 1
        assert commissions == 1

    finally:
        db.close()


def test_failure_callback_can_retry_after_refund_processing_error(
    setup_consumer,
    monkeypatch,
):
    data = setup_consumer
    original_transition = consumer_module.transition_payment
    should_fail = True

    def fail_once(db, payment, new_status, reason):
        nonlocal should_fail

        if new_status == "Refunded" and should_fail:
            should_fail = False
            raise RuntimeError("Simulated failure")

        return original_transition(db, payment, new_status, reason)

    monkeypatch.setattr(
        consumer_module,
        "transition_payment",
        fail_once,
    )

    payload = {
        "payment_reference": str(data["payment_id"]),
        "outcome": "FAILED",
    }

    with pytest.raises(RuntimeError):
        asyncio.run(data["consumer"].handle(payload))

    # The payment is Failed, and its held funds have already been released.
    db = data["factory"]()
    try:
        payment = db.get(Payment, data["payment_id"])
        assert payment.status == "Failed"
    finally:
        db.close()

    # Retrying should finish the transition without releasing twice.
    asyncio.run(data["consumer"].handle(payload))

    db = data["factory"]()
    try:
        payment = db.get(Payment, data["payment_id"])
        assert payment.status == "Refunded"

        release_entries = (
            db.query(LedgerEntry)
            .filter(
                LedgerEntry.wallet_id == data["customer_wallet_id"],
                LedgerEntry.entry_type == "Release",
                LedgerEntry.reference == str(data["payment_id"]),
            )
            .count()
        )

        assert release_entries == 2

    finally:
        db.close()


def test_success_callback_retries_commission_after_payment_completed(
    setup_consumer,
    monkeypatch,
):
    data = setup_consumer

    original_commission = consumer_module.credit_agent_commission
    should_fail = True

    def fail_commission_once(db, payment):
        nonlocal should_fail

        if should_fail:
            should_fail = False
            raise RuntimeError("Simulated commission failure")

        return original_commission(db, payment)

    monkeypatch.setattr(
        consumer_module,
        "credit_agent_commission",
        fail_commission_once,
    )

    payload = {
        "payment_reference": str(data["payment_id"]),
        "outcome": "SUCCESS",
    }

    # First callback captures funds and completes the payment,
    # but commission processing fails.
    with pytest.raises(RuntimeError, match="Simulated commission failure"):
        asyncio.run(data["consumer"].handle(payload))

    db = data["factory"]()
    try:
        payment = db.get(Payment, data["payment_id"])
        assert payment.status == "Completed"

        captures = (
            db.query(LedgerEntry)
            .filter(
                LedgerEntry.wallet_id == data["customer_wallet_id"],
                LedgerEntry.entry_type == "Capture",
                LedgerEntry.reference == str(data["payment_id"]),
            )
            .count()
        )

        commissions = (
            db.query(LedgerEntry)
            .filter(
                LedgerEntry.wallet_id == data["agent_wallet_id"],
                LedgerEntry.entry_type == "Commission",
                LedgerEntry.reference == f"COMMISSION-{data['payment_id']}",
            )
            .count()
        )

        assert captures == 1
        assert commissions == 0

    finally:
        db.close()

    # Second callback retries commission without capturing funds again.
    asyncio.run(data["consumer"].handle(payload))

    db = data["factory"]()
    try:
        payment = db.get(Payment, data["payment_id"])
        assert payment.status == "Completed"

        captures = (
            db.query(LedgerEntry)
            .filter(
                LedgerEntry.wallet_id == data["customer_wallet_id"],
                LedgerEntry.entry_type == "Capture",
                LedgerEntry.reference == str(data["payment_id"]),
            )
            .count()
        )

        commissions = (
            db.query(LedgerEntry)
            .filter(
                LedgerEntry.wallet_id == data["agent_wallet_id"],
                LedgerEntry.entry_type == "Commission",
                LedgerEntry.reference == f"COMMISSION-{data['payment_id']}",
            )
            .count()
        )

        assert captures == 1
        assert commissions == 1

    finally:
        db.close()


def test_duplicate_failure_callback_does_not_release_twice(
    setup_consumer,
):
    data = setup_consumer

    payload = {
        "payment_reference": str(data["payment_id"]),
        "outcome": "FAILED",
    }

    asyncio.run(data["consumer"].handle(payload))
    asyncio.run(data["consumer"].handle(payload))

    db = data["factory"]()
    try:
        payment = db.get(Payment, data["payment_id"])
        assert payment.status == "Refunded"

        release_entries = (
            db.query(LedgerEntry)
            .filter(
                LedgerEntry.wallet_id == data["customer_wallet_id"],
                LedgerEntry.entry_type == "Release",
                LedgerEntry.reference == str(data["payment_id"]),
            )
            .count()
        )

        assert release_entries == 2

    finally:
        db.close()


def test_failed_callback_after_completed_payment_is_ignored(
    setup_consumer,
):
    data = setup_consumer

    asyncio.run(
        data["consumer"].handle(
            {
                "payment_reference": str(data["payment_id"]),
                "outcome": "SUCCESS",
            }
        )
    )

    asyncio.run(
        data["consumer"].handle(
            {
                "payment_reference": str(data["payment_id"]),
                "outcome": "FAILED",
            }
        )
    )

    db = data["factory"]()
    try:
        payment = db.get(Payment, data["payment_id"])
        assert payment.status == "Completed"

        captures = (
            db.query(LedgerEntry)
            .filter(
                LedgerEntry.wallet_id == data["customer_wallet_id"],
                LedgerEntry.entry_type == "Capture",
                LedgerEntry.reference == str(data["payment_id"]),
            )
            .count()
        )

        releases = (
            db.query(LedgerEntry)
            .filter(
                LedgerEntry.wallet_id == data["customer_wallet_id"],
                LedgerEntry.entry_type == "Release",
                LedgerEntry.reference == str(data["payment_id"]),
            )
            .count()
        )

        assert captures == 1
        assert releases == 0

    finally:
        db.close()


def test_success_callback_after_refunded_payment_is_ignored(
    setup_consumer,
):
    data = setup_consumer

    asyncio.run(
        data["consumer"].handle(
            {
                "payment_reference": str(data["payment_id"]),
                "outcome": "FAILED",
            }
        )
    )

    asyncio.run(
        data["consumer"].handle(
            {
                "payment_reference": str(data["payment_id"]),
                "outcome": "SUCCESS",
            }
        )
    )

    db = data["factory"]()
    try:
        payment = db.get(Payment, data["payment_id"])
        assert payment.status == "Refunded"

        captures = (
            db.query(LedgerEntry)
            .filter(
                LedgerEntry.wallet_id == data["customer_wallet_id"],
                LedgerEntry.entry_type == "Capture",
                LedgerEntry.reference == str(data["payment_id"]),
            )
            .count()
        )

        releases = (
            db.query(LedgerEntry)
            .filter(
                LedgerEntry.wallet_id == data["customer_wallet_id"],
                LedgerEntry.entry_type == "Release",
                LedgerEntry.reference == str(data["payment_id"]),
            )
            .count()
        )

        commissions = (
            db.query(LedgerEntry)
            .filter(
                LedgerEntry.wallet_id == data["agent_wallet_id"],
                LedgerEntry.entry_type == "Commission",
                LedgerEntry.reference == f"COMMISSION-{data['payment_id']}",
            )
            .count()
        )

        assert captures == 0
        assert releases == 2
        assert commissions == 0

    finally:
        db.close()


@pytest.mark.parametrize(
    ("payload", "expected_error"),
    [
        (
            {"payment_reference": "invalid", "outcome": "SUCCESS"},
            "payment_reference must be numeric",
        ),
        (
            {"payment_reference": "1", "outcome": "PENDING"},
            "Unsupported TopUpNet outcome",
        ),
    ],
)
def test_invalid_callback_payload_is_rejected(
    setup_consumer,
    payload,
    expected_error,
):
    with pytest.raises(ValueError, match=expected_error):
        asyncio.run(setup_consumer["consumer"].handle(payload))
