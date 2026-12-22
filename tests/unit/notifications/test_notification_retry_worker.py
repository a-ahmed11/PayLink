import asyncio

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.database import Base
from app.models.notifications import NotificationRecord
from app.notifications.providers import MockSMSProvider
from app.notifications.retry_worker import notification_retry_loop
from app.notifications.service import NotificationService


def test_running_worker_retries_failed_sms_automatically_to_undelivered():
    engine = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
    )
    Base.metadata.create_all(bind=engine)
    factory = sessionmaker(bind=engine)
    sms = MockSMSProvider(default_success=False)

    async def run_worker():
        db = factory()
        try:
            records = await NotificationService(
                db, {"sms": sms}
            ).notify_payment_outcome(
                "payment.failed",
                {
                    "payment_reference": "WORKER-SMS-1",
                    "phone_number": "01000000000",
                    "reason": "Test failure",
                },
            )
            notification_id = records[0].notification_id
            assert records[0].status == "Failed"
        finally:
            db.close()

        worker = asyncio.create_task(
            notification_retry_loop(
                factory,
                {"sms": sms},
                poll_interval_seconds=0.01,
            )
        )
        try:
            for _ in range(100):
                await asyncio.sleep(0.005)
                verifier = factory()
                try:
                    record = verifier.get(NotificationRecord, notification_id)
                    if record.status == "Undelivered":
                        break
                finally:
                    verifier.close()
        finally:
            worker.cancel()
            try:
                await worker
            except asyncio.CancelledError:
                pass

        verifier = factory()
        try:
            record = verifier.get(NotificationRecord, notification_id)
            assert record.status == "Undelivered"
            assert record.retry_count == 3
        finally:
            verifier.close()

    try:
        asyncio.run(run_worker())
        # One initial delivery plus exactly three automatic retries.
        assert len(sms.sent_messages) == 4
    finally:
        Base.metadata.drop_all(bind=engine)
        engine.dispose()
