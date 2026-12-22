"""Background retry worker for persisted SMS and Email notifications."""

import asyncio
import logging
from collections.abc import Callable, Mapping

from sqlalchemy.orm import Session

from app.database import SessionLocal
from app.notifications.bootstrap import mock_notification_providers
from app.notifications.providers import NotificationProvider
from app.notifications.service import NotificationService

logger = logging.getLogger(__name__)
NOTIFICATION_RETRY_POLL_INTERVAL_SECONDS = 5


async def retry_failed_notifications_once(
    session_factory: Callable[[], Session] = SessionLocal,
    providers: Mapping[str, NotificationProvider] = mock_notification_providers,
) -> dict[str, int]:
    """Retry all currently failed retryable notifications once."""
    db = session_factory()
    try:
        return await NotificationService(db, providers).retry_failed_once()
    finally:
        db.close()


async def notification_retry_loop(
    session_factory: Callable[[], Session] = SessionLocal,
    providers: Mapping[str, NotificationProvider] = mock_notification_providers,
    *,
    poll_interval_seconds: float = NOTIFICATION_RETRY_POLL_INTERVAL_SECONDS,
) -> None:
    """Run notification retries until the FastAPI application shuts down."""
    if poll_interval_seconds <= 0:
        raise ValueError("poll_interval_seconds must be positive")

    logger.info("Notification retry worker started")
    while True:
        # Wait before the first retry so the initial notification failure is
        # committed by the event observer before the worker scans the table.
        await asyncio.sleep(poll_interval_seconds)
        try:
            result = await retry_failed_notifications_once(session_factory, providers)
            if result["attempted"]:
                logger.info("Notification retry iteration: %s", result)
        except asyncio.CancelledError:
            raise
        except Exception:
            logger.exception("Notification retry worker iteration failed")
