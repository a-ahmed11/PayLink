import asyncio

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.database import Base
from app.notifications.commands import RetryNotificationCommand
from app.notifications.providers import (
    MockEmailProvider,
    MockPushProvider,
    MockSMSProvider,
)
from app.notifications.service import NotificationService


def make_session():
    engine = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
    )
    Base.metadata.create_all(bind=engine)
    db = sessionmaker(bind=engine)()
    db.info["test_engine"] = engine
    return db


def test_sms_is_marked_undelivered_after_three_retries_but_push_is_separate():
    db = make_session()
    try:
        sms = MockSMSProvider([False, False, False, False])
        push = MockPushProvider([True])
        service = NotificationService(db, {"sms": sms, "push": push})
        records = asyncio.run(
            service.notify_payment_outcome(
                "payment.completed",
                {
                    "payment_reference": "1001",
                    "phone_number": "01000000000",
                    "push_token": "device-1",
                    "amount": "352.50",
                },
            )
        )
        sms_record = next(item for item in records if item.channel == "sms")
        push_record = next(item for item in records if item.channel == "push")
        assert sms_record.status == "Failed"
        assert push_record.status == "Delivered"
        for _ in range(3):
            asyncio.run(service.retry_notification(sms_record.notification_id))
        db.refresh(sms_record)
        assert sms_record.status == "Undelivered"
        assert sms_record.retry_count == 3
        assert push_record.status == "Delivered"
        assert len(sms.sent_messages) == 4
    finally:
        engine = db.info.pop("test_engine")
        db.close()
        engine.dispose()


def test_sms_retry_can_succeed_and_stops_after_delivery():
    db = make_session()
    try:
        sms = MockSMSProvider([False, True])
        service = NotificationService(db, {"sms": sms})
        records = asyncio.run(
            service.notify_payment_outcome(
                "payment.failed",
                {
                    "payment_reference": "1002",
                    "phone_number": "01000000001",
                    "reason": "Biller declined",
                },
            )
        )
        record = records[0]
        command = RetryNotificationCommand(service, record.notification_id)
        assert asyncio.run(command.execute()) is True
        db.refresh(record)
        assert record.status == "Delivered"
        assert record.retry_count == 1
        assert asyncio.run(command.execute()) is True
        assert len(sms.sent_messages) == 2
    finally:
        engine = db.info.pop("test_engine")
        db.close()
        engine.dispose()


def test_email_retry_is_supported_and_push_retry_is_not_assumed():
    db = make_session()
    try:
        email = MockEmailProvider([False, True])
        push = MockPushProvider([False])
        service = NotificationService(db, {"email": email, "push": push})
        records = asyncio.run(
            service.notify_payment_outcome(
                "payment.unknown",
                {
                    "payment_reference": "1003",
                    "email": "customer@example.com",
                    "push_token": "device-3",
                },
            )
        )
        email_record = next(item for item in records if item.channel == "email")
        push_record = next(item for item in records if item.channel == "push")
        assert asyncio.run(service.retry_notification(email_record.notification_id))
        assert email_record.status == "Delivered"
        assert not asyncio.run(service.retry_notification(push_record.notification_id))
        assert push_record.retry_count == 0
    finally:
        engine = db.info.pop("test_engine")
        db.close()
        engine.dispose()


def test_replayed_payment_event_is_idempotent_across_service_instances():
    from app.models.notifications import NotificationRecord

    db = make_session()
    try:
        sms = MockSMSProvider([True, True])
        payload = {
            "event_id": "payment-completed:2026:1005",
            "payment_reference": "1005",
            "phone_number": "01000000005",
            "amount": "25.00",
        }

        first = asyncio.run(
            NotificationService(db, {"sms": sms}).notify_payment_outcome(
                "payment.completed", payload
            )
        )
        # Simulate a redelivery after the original event handler was recreated.
        second = asyncio.run(
            NotificationService(db, {"sms": sms}).notify_payment_outcome(
                "payment.completed", payload
            )
        )

        assert first[0].notification_id == second[0].notification_id
        assert db.query(NotificationRecord).count() == 1
        assert len(sms.sent_messages) == 1
    finally:
        engine = db.info.pop("test_engine")
        db.close()
        engine.dispose()
