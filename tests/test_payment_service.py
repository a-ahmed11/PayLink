import asyncio
from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal
from threading import Barrier, Lock

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.database import Base
from app.integrations.base_adapter import BillerTimeoutError
from app.models.accounts import LedgerEntry, User, Wallet
from app.models.catalog import Biller, BillerService, RequiredField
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

    assert payment.status == PaymentStatus.COMPLETED.value

    wallet_balances = balances(db_session, wallet.wallet_id)

    assert wallet_balances["available"] == Decimal("895.00")
    assert wallet_balances["held"] == Decimal("0.00")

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


def create_funded_test_wallet(db_session, name, email, phone, reference):
    user = User(
        name=name,
        email=email,
        phone=phone,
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
            reference=reference,
        )
    )
    db_session.commit()

    return user, wallet


def test_process_payment_publishes_completed_event(
    db_session, sample_service, monkeypatch
):
    user, wallet = create_funded_test_wallet(
        db_session,
        "Completed Event Test",
        "completed-event@example.com",
        "01000000201",
        "TEST-COMPLETED-EVENT-TOPUP",
    )

    published_events = []

    async def fake_publish(event_name, payload):
        published_events.append((event_name, payload))

    monkeypatch.setattr(
        "app.payments.service.event_bus.publish",
        fake_publish,
    )

    class FakeAdapter:
        async def pay(self, request):
            return {"status": "SUCCESS", "message": "Payment successful"}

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
            idempotency_key="event-completed-001",
            customer_fields={"meter_number": "123456789"},
        )
    )

    assert payment.status == PaymentStatus.COMPLETED.value
    assert len(published_events) == 1

    event_name, payload = published_events[0]

    assert event_name == "payment.completed"
    assert payload["event_type"] == "payment.completed"
    assert payload["payment_reference"] == str(payment.payment_id)
    assert payload["phone_number"] == user.phone
    assert payload["email"] == user.email
    assert payload["amount"] == "100.00"
    assert payload["reason"] == "Biller confirmed successful payment"


def test_process_payment_publishes_failed_event(
    db_session, sample_service, monkeypatch
):
    user, wallet = create_funded_test_wallet(
        db_session,
        "Failed Event Test",
        "failed-event@example.com",
        "01000000202",
        "TEST-FAILED-EVENT-TOPUP",
    )

    published_events = []

    async def fake_publish(event_name, payload):
        published_events.append((event_name, payload))

    monkeypatch.setattr(
        "app.payments.service.event_bus.publish",
        fake_publish,
    )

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
            idempotency_key="event-failed-001",
            customer_fields={"meter_number": "123456789"},
        )
    )

    assert payment.status == PaymentStatus.REFUNDED.value

    wallet_balances = balances(db_session, wallet.wallet_id)
    assert wallet_balances["held"] == Decimal("0.00")

    assert len(published_events) == 1

    event_name, payload = published_events[0]

    assert event_name == "payment.failed"
    assert payload["event_type"] == "payment.failed"
    assert payload["payment_reference"] == str(payment.payment_id)
    assert payload["phone_number"] == user.phone
    assert payload["email"] == user.email
    assert payload["amount"] == "100.00"
    assert payload["reason"] == "Biller rejected payment"


def test_process_payment_publishes_unknown_event(
    db_session, sample_service, monkeypatch
):
    user, wallet = create_funded_test_wallet(
        db_session,
        "Unknown Event Test",
        "unknown-event@example.com",
        "01000000203",
        "TEST-UNKNOWN-EVENT-TOPUP",
    )

    published_events = []

    async def fake_publish(event_name, payload):
        published_events.append((event_name, payload))

    monkeypatch.setattr(
        "app.payments.service.event_bus.publish",
        fake_publish,
    )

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
            idempotency_key="event-unknown-001",
            customer_fields={"meter_number": "123456789"},
        )
    )

    assert payment.status == PaymentStatus.UNKNOWN.value

    wallet_balances = balances(db_session, wallet.wallet_id)
    assert wallet_balances["held"] == Decimal("105.00")

    assert len(published_events) == 1

    event_name, payload = published_events[0]

    assert event_name == "payment.unknown"
    assert payload["event_type"] == "payment.unknown"
    assert payload["payment_reference"] == str(payment.payment_id)
    assert payload["phone_number"] == user.phone
    assert payload["email"] == user.email
    assert payload["amount"] == "100.00"
    assert payload["reason"] == "Biller returned uncertain status: PENDING"


def test_process_payment_duplicate_idempotency_key_does_not_charge_twice(
    db_session, sample_service, monkeypatch
):
    user, wallet = create_funded_test_wallet(
        db_session,
        "Duplicate Idempotency Test",
        "duplicate-idempotency@example.com",
        "01000000301",
        "TEST-DUPLICATE-IDEMPOTENCY-TOPUP",
    )

    adapter_calls = []

    class FakeAdapter:
        async def pay(self, request):
            adapter_calls.append(request)
            return {
                "status": "SUCCESS",
                "message": "Payment successful",
            }

    class FakeFactory:
        def create(self, biller_name):
            return FakeAdapter()

    monkeypatch.setattr(
        "app.payments.service.get_biller_factory",
        lambda: FakeFactory(),
    )

    payment_data = {
        "db": db_session,
        "user_id": user.user_id,
        "wallet_id": wallet.wallet_id,
        "service_id": sample_service.service_id,
        "amount": Decimal("100.00"),
        "fee": Decimal("5.00"),
        "total_amount": Decimal("105.00"),
        "idempotency_key": "duplicate-payment-key-001",
        "customer_fields": {"meter_number": "123456789"},
    }

    first_payment = asyncio.run(process_payment(**payment_data))
    second_payment = asyncio.run(process_payment(**payment_data))

    assert first_payment.payment_id == second_payment.payment_id
    assert first_payment.status == PaymentStatus.COMPLETED.value
    assert second_payment.status == PaymentStatus.COMPLETED.value

    assert len(adapter_calls) == 1

    payment_count = (
        db_session.query(Payment)
        .filter_by(
            user_id=user.user_id,
            idempotency_key="duplicate-payment-key-001",
        )
        .count()
    )
    assert payment_count == 1

    wallet_balances = balances(db_session, wallet.wallet_id)

    assert wallet_balances["available"] == Decimal("895.00")
    assert wallet_balances["held"] == Decimal("0.00")


def test_process_payment_same_idempotency_key_with_different_data_is_rejected(
    db_session, sample_service, monkeypatch
):
    user, wallet = create_funded_test_wallet(
        db_session,
        "Different Idempotency Data Test",
        "different-idempotency@example.com",
        "01000000302",
        "TEST-DIFFERENT-IDEMPOTENCY-TOPUP",
    )

    adapter_calls = []

    class FakeAdapter:
        async def pay(self, request):
            adapter_calls.append(request)
            return {
                "status": "SUCCESS",
                "message": "Payment successful",
            }

    class FakeFactory:
        def create(self, biller_name):
            return FakeAdapter()

    monkeypatch.setattr(
        "app.payments.service.get_biller_factory",
        lambda: FakeFactory(),
    )

    idempotency_key = "different-payload-key-001"

    first_payment = asyncio.run(
        process_payment(
            db=db_session,
            user_id=user.user_id,
            wallet_id=wallet.wallet_id,
            service_id=sample_service.service_id,
            amount=Decimal("100.00"),
            fee=Decimal("5.00"),
            total_amount=Decimal("105.00"),
            idempotency_key=idempotency_key,
            customer_fields={"meter_number": "123456789"},
        )
    )

    assert first_payment.status == PaymentStatus.COMPLETED.value

    with pytest.raises(
        ValueError,
        match="Idempotency key was already used with different data",
    ):
        asyncio.run(
            process_payment(
                db=db_session,
                user_id=user.user_id,
                wallet_id=wallet.wallet_id,
                service_id=sample_service.service_id,
                amount=Decimal("200.00"),
                fee=Decimal("5.00"),
                total_amount=Decimal("205.00"),
                idempotency_key=idempotency_key,
                customer_fields={"meter_number": "123456789"},
            )
        )

    assert len(adapter_calls) == 1

    payment_count = (
        db_session.query(Payment)
        .filter_by(
            user_id=user.user_id,
            idempotency_key=idempotency_key,
        )
        .count()
    )
    assert payment_count == 1

    wallet_balances = balances(db_session, wallet.wallet_id)

    assert wallet_balances["available"] == Decimal("895.00")
    assert wallet_balances["held"] == Decimal("0.00")


def test_process_payment_concurrent_duplicate_requests(tmp_path, monkeypatch):
    database_path = tmp_path / "concurrent_idempotency.db"

    engine = create_engine(
        f"sqlite:///{database_path}",
        connect_args={
            "check_same_thread": False,
            "timeout": 30,
        },
    )

    Base.metadata.create_all(bind=engine)

    TestingSessionLocal = sessionmaker(
        autocommit=False,
        autoflush=False,
        bind=engine,
    )

    try:
        setup_db = TestingSessionLocal()

        user = User(
            name="Concurrent Test",
            email="concurrent@example.com",
            phone="01000000401",
        )
        setup_db.add(user)
        setup_db.flush()

        wallet = Wallet(user_id=user.user_id)
        biller = Biller(name="TestElectroCo")

        setup_db.add_all([wallet, biller])
        setup_db.flush()

        service = BillerService(
            biller_id=biller.biller_id,
            name="TestElectricity",
            service_type="Electricity",
        )
        setup_db.add(service)
        setup_db.flush()

        setup_db.add(
            RequiredField(
                service_id=service.service_id,
                name="meter_number",
                label="Meter Number",
                data_type="string",
                is_required=True,
            )
        )

        setup_db.add(
            LedgerEntry(
                wallet_id=wallet.wallet_id,
                entry_type="TopUp",
                bucket="available",
                direction="credit",
                amount=Decimal("1000.00"),
                reason="Test opening balance",
                reference="CONCURRENT-IDEMPOTENCY-TOPUP",
            )
        )

        setup_db.commit()

        user_id = user.user_id
        wallet_id = wallet.wallet_id
        service_id = service.service_id

        setup_db.close()

        request_barrier = Barrier(2)

        def synchronized_fraud_check(**kwargs):
            request_barrier.wait(timeout=15)

        monkeypatch.setattr(
            "app.payments.service.check_fraud_rules",
            synchronized_fraud_check,
        )

        adapter_calls = []
        adapter_calls_lock = Lock()

        class FakeAdapter:
            async def pay(self, request):
                with adapter_calls_lock:
                    adapter_calls.append(request)

                return {
                    "status": "SUCCESS",
                    "message": "Payment successful",
                }

        class FakeFactory:
            def create(self, biller_name):
                return FakeAdapter()

        monkeypatch.setattr(
            "app.payments.service.get_biller_factory",
            lambda: FakeFactory(),
        )

        def submit_payment():
            db = TestingSessionLocal()

            try:
                payment = asyncio.run(
                    process_payment(
                        db=db,
                        user_id=user_id,
                        wallet_id=wallet_id,
                        service_id=service_id,
                        amount=Decimal("100.00"),
                        fee=Decimal("5.00"),
                        total_amount=Decimal("105.00"),
                        idempotency_key="concurrent-key-001",
                        customer_fields={
                            "meter_number": "123456789",
                        },
                    )
                )
                return payment.payment_id
            finally:
                db.close()

        with ThreadPoolExecutor(max_workers=2) as executor:
            futures = [
                executor.submit(submit_payment),
                executor.submit(submit_payment),
            ]

            payment_ids = [future.result(timeout=45) for future in futures]

        assert payment_ids[0] == payment_ids[1]
        assert len(adapter_calls) == 1

        verification_db = TestingSessionLocal()

        try:
            payment_count = (
                verification_db.query(Payment)
                .filter_by(
                    user_id=user_id,
                    idempotency_key="concurrent-key-001",
                )
                .count()
            )

            assert payment_count == 1

            payment = (
                verification_db.query(Payment)
                .filter_by(payment_id=payment_ids[0])
                .one()
            )

            assert payment.status == PaymentStatus.COMPLETED.value

            wallet_balances = balances(
                verification_db,
                wallet_id,
            )

            assert wallet_balances["available"] == Decimal("895.00")
            assert wallet_balances["held"] == Decimal("0.00")

        finally:
            verification_db.close()

    finally:
        Base.metadata.drop_all(bind=engine)
        engine.dispose()
