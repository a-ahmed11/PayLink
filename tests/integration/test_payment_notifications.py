import asyncio
from decimal import Decimal

import pytest
from sqlalchemy.orm import sessionmaker

from app.events.bus import AsyncEventBus
from app.models.accounts import LedgerEntry, User, Wallet
from app.models.notifications import NotificationRecord
from app.notifications.observer import NotificationObserver
from app.notifications.providers import (
    MockEmailProvider,
    MockPushProvider,
    MockSMSProvider,
)
from app.payments.service import process_payment
from app.payments.status import PaymentStatus
from app.wallet.service import balances


@pytest.fixture
def notification_integration(db_session, monkeypatch):
    """Connect Payment Service to a real Notification Observer in the test DB."""

    test_event_bus = AsyncEventBus()

    test_session_factory = sessionmaker(
        bind=db_session.get_bind(),
        autocommit=False,
        autoflush=False,
    )

    sms_provider = MockSMSProvider()
    push_provider = MockPushProvider()
    email_provider = MockEmailProvider()

    providers = {
        "sms": sms_provider,
        "push": push_provider,
        "email": email_provider,
    }

    observer = NotificationObserver(
        event_bus=test_event_bus,
        session_factory=test_session_factory,
        providers=providers,
    )

    monkeypatch.setattr(
        "app.payments.service.event_bus",
        test_event_bus,
    )

    yield {
        "event_bus": test_event_bus,
        "observer": observer,
        "sms": sms_provider,
        "push": push_provider,
        "email": email_provider,
    }

    observer.close()


def create_funded_wallet(db_session, reference):
    user = User(
        name="Payment Notification Test",
        email="notification-test@example.com",
        phone="01000000999",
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


def configure_fake_biller(monkeypatch, biller_response):
    class FakeAdapter:
        async def pay(self, request):
            return biller_response

    class FakeFactory:
        def create(self, biller_name):
            return FakeAdapter()

    monkeypatch.setattr(
        "app.payments.service.get_biller_factory",
        lambda: FakeFactory(),
    )


@pytest.mark.parametrize(
    ("biller_response", "expected_status", "expected_event"),
    [
        (
            {"status": "SUCCESS", "message": "Payment successful"},
            PaymentStatus.COMPLETED.value,
            "payment.completed",
        ),
        (
            {"status": "FAILED", "message": "Biller rejected payment"},
            PaymentStatus.REFUNDED.value,
            "payment.failed",
        ),
        (
            {"status": "PENDING", "message": "Payment is processing"},
            PaymentStatus.UNKNOWN.value,
            "payment.unknown",
        ),
    ],
)
def test_payment_outcome_reaches_notification_observer(
    db_session,
    sample_service,
    notification_integration,
    monkeypatch,
    biller_response,
    expected_status,
    expected_event,
):
    user, wallet = create_funded_wallet(
        db_session,
        f"NOTIFICATION-{expected_event}",
    )

    configure_fake_biller(monkeypatch, biller_response)

    payment = asyncio.run(
        process_payment(
            db=db_session,
            user_id=user.user_id,
            wallet_id=wallet.wallet_id,
            service_id=sample_service.service_id,
            amount=Decimal("100.00"),
            fee=Decimal("5.00"),
            total_amount=Decimal("105.00"),
            idempotency_key=f"notification-{expected_event}",
            customer_fields={"meter_number": "123456789"},
        )
    )

    assert payment.status == expected_status

    notifications = (
        db_session.query(NotificationRecord)
        .filter_by(payment_reference=str(payment.payment_id))
        .order_by(NotificationRecord.notification_id)
        .all()
    )

    # User has a phone number and email, but no push_token.
    assert len(notifications) == 2

    channels = {record.channel for record in notifications}

    assert channels == {"sms", "email"}

    for record in notifications:
        assert record.payment_reference == str(payment.payment_id)
        assert record.status == "Delivered"
        assert record.message

    assert len(notification_integration["sms"].sent_messages) == 1
    assert len(notification_integration["email"].sent_messages) == 1

    assert notification_integration["event_bus"].last_errors == []


def test_sms_failure_does_not_reverse_successful_payment(
    db_session,
    sample_service,
    notification_integration,
    monkeypatch,
):
    user, wallet = create_funded_wallet(
        db_session,
        "NOTIFICATION-SMS-FAILURE",
    )

    # Simulate an unavailable SMS provider.
    notification_integration["sms"].outcomes.append(False)

    configure_fake_biller(
        monkeypatch,
        {"status": "SUCCESS", "message": "Payment successful"},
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
            idempotency_key="notification-sms-failure-001",
            customer_fields={"meter_number": "123456789"},
        )
    )

    # Payment must remain successful even if SMS delivery fails.
    assert payment.status == PaymentStatus.COMPLETED.value

    wallet_balances = balances(db_session, wallet.wallet_id)

    assert wallet_balances["available"] == Decimal("895.00")
    assert wallet_balances["held"] == Decimal("0.00")

    notifications = (
        db_session.query(NotificationRecord)
        .filter_by(payment_reference=str(payment.payment_id))
        .all()
    )

    assert len(notifications) == 2

    sms_record = next(record for record in notifications if record.channel == "sms")
    email_record = next(record for record in notifications if record.channel == "email")

    assert sms_record.status == "Failed"
    assert sms_record.last_error == "mock-sms unavailable"

    assert email_record.status == "Delivered"

    assert notification_integration["event_bus"].last_errors == []


def test_aquaco_decline_releases_funds_and_sms_contains_biller_reason(
    db_session,
    notification_integration,
    monkeypatch,
):
    import httpx

    from app.integrations.aquaco_adapter import AquaCoAdapter
    from app.mocks import aquaco
    from app.models.catalog import Biller, BillerService, RequiredField

    monkeypatch.setenv("AQUACO_MOCK_DELAY_SECONDS", "0")
    aquaco.reset_mock_state()
    user, wallet = create_funded_wallet(db_session, "AQUACO-FAILURE-E2E")
    biller = Biller(name="AquaCo", integration_type="SOAP_XML")
    db_session.add(biller)
    db_session.flush()
    service = BillerService(
        biller_id=biller.biller_id,
        name="Water",
        service_type="water",
    )
    db_session.add(service)
    db_session.flush()
    db_session.add(
        RequiredField(
            service_id=service.service_id,
            name="account_number",
            label="Account Number",
            data_type="string",
            is_required=True,
        )
    )
    db_session.commit()

    async def run_payment():
        transport = httpx.ASGITransport(app=aquaco.app)
        async with httpx.AsyncClient(
            transport=transport, base_url="http://aquaco"
        ) as client:
            adapter = AquaCoAdapter("http://aquaco", client=client)

            class Factory:
                def create(self, biller_name):
                    assert biller_name == "AquaCo"
                    return adapter

            monkeypatch.setattr(
                "app.payments.service.get_biller_factory", lambda: Factory()
            )
            return await process_payment(
                db=db_session,
                user_id=user.user_id,
                wallet_id=wallet.wallet_id,
                service_id=service.service_id,
                amount=Decimal("150.00"),
                fee=Decimal("0.00"),
                total_amount=Decimal("150.00"),
                idempotency_key="aquaco-failure-e2e-001",
                customer_fields={"account_number": "AQC-OVERPAY"},
            )

    payment = asyncio.run(run_payment())
    assert payment.status == PaymentStatus.REFUNDED.value
    wallet_balances = balances(db_session, wallet.wallet_id)
    assert wallet_balances["available"] == Decimal("1000.00")
    assert wallet_balances["held"] == Decimal("0.00")

    sms_record = (
        db_session.query(NotificationRecord)
        .filter_by(payment_reference=str(payment.payment_id), channel="sms")
        .one()
    )
    assert sms_record.status == "Delivered"
    assert "exceeds the outstanding bill amount" in sms_record.message


def test_electroco_timeout_keeps_funds_held_and_notifies_customer(
    db_session,
    sample_service,
    notification_integration,
    monkeypatch,
):
    from app.integrations.base_adapter import BillerTimeoutError

    user, wallet = create_funded_wallet(db_session, "NOTIFICATION-TIMEOUT-E2E")

    class TimeoutAdapter:
        async def pay(self, request):
            raise BillerTimeoutError("ElectroCo request timed out")

    class Factory:
        def create(self, biller_name):
            return TimeoutAdapter()

    monkeypatch.setattr(
        "app.payments.service.get_biller_factory", lambda: Factory()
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
            idempotency_key="notification-timeout-e2e-001",
            customer_fields={"meter_number": "123456789"},
        )
    )

    assert payment.status == PaymentStatus.UNKNOWN.value
    wallet_balances = balances(db_session, wallet.wallet_id)
    assert wallet_balances["available"] == Decimal("895.00")
    assert wallet_balances["held"] == Decimal("105.00")
    sms_record = (
        db_session.query(NotificationRecord)
        .filter_by(payment_reference=str(payment.payment_id), channel="sms")
        .one()
    )
    assert sms_record.status == "Delivered"
    assert "still being processed" in sms_record.message
    assert "remain on hold" in sms_record.message
