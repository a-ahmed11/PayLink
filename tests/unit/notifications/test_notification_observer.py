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
