import asyncio

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.database import Base
from app.events.bus import AsyncEventBus
from app.models.notifications import NotificationRecord
from app.notifications.observer import NotificationObserver
from app.notifications.providers import MockPushProvider, MockSMSProvider


def test_observer_converts_payment_event_into_sms_and_push_records():
    engine = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
    )
    Base.metadata.create_all(bind=engine)
    factory = sessionmaker(bind=engine)
    db = factory()
    bus = AsyncEventBus()
    sms = MockSMSProvider()
    push = MockPushProvider()
    observer = NotificationObserver(
        bus, factory, {"sms": sms, "push": push}
    )
    try:
        asyncio.run(
            bus.publish(
                "payment.completed",
                {
                    "event_type": "payment.completed",
                    "payment_reference": "5001",
                    "phone_number": "01000000000",
                    "push_token": "device-token",
                    "amount": "352.50",
                },
            )
        )
        records = db.query(NotificationRecord).all()
        assert len(records) == 2
        assert {item.channel for item in records} == {"sms", "push"}
        assert all(item.status == "Delivered" for item in records)
        assert len(sms.sent_messages) == 1
        assert len(push.sent_messages) == 1
    finally:
        observer.close()
        db.close()
        engine.dispose()


def test_sms_outage_does_not_escape_publisher_and_retries_to_undelivered():
    from app.models.notifications import NotificationRecord
    from app.notifications.providers import MockSMSProvider
    from app.notifications.service import NotificationService

    engine = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
    )
    Base.metadata.create_all(bind=engine)
    factory = sessionmaker(bind=engine)
    bus = AsyncEventBus()
    sms = MockSMSProvider([False, False, False, False])
    observer = NotificationObserver(bus, factory, {"sms": sms})
    try:
        delivered_subscribers = asyncio.run(
            bus.publish(
                "payment.completed",
                {
                    "event_type": "payment.completed",
                    "payment_reference": "SMS-OUTAGE-1",
                    "phone_number": "01000000000",
                    "amount": "352.50",
                },
            )
        )

        db = factory()
        try:
            record = db.query(NotificationRecord).one()
            notification_id = record.notification_id
            assert record.status == "Failed"
            assert record.retry_count == 0
        finally:
            db.close()

        retry_db = factory()
        try:
            service = NotificationService(retry_db, {"sms": sms})
            for _ in range(3):
                assert asyncio.run(service.retry_notification(notification_id)) is False
            final_record = retry_db.get(NotificationRecord, notification_id)
            assert final_record.status == "Undelivered"
            assert final_record.retry_count == 3
        finally:
            retry_db.close()

        assert delivered_subscribers == 1
        assert bus.last_errors == []
        assert len(sms.sent_messages) == 4
    finally:
        observer.close()
        engine.dispose()

