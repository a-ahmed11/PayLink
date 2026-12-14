"""Observer that turns payment outcome events into customer notifications."""

from collections.abc import Callable, Mapping
from typing import Any

from sqlalchemy.orm import Session

from app.events.bus import AsyncEventBus
from app.notifications.providers import NotificationProvider
from app.notifications.service import NotificationService


class NotificationObserver:
    """Subscribe to payment outcome events and dispatch channel notifications."""

    def __init__(
        self,
        event_bus: AsyncEventBus,
        session_factory: Callable[[], Session],
        providers: Mapping[str, NotificationProvider],
    ) -> None:
        self.event_bus = event_bus
        self.session_factory = session_factory
        self.providers = providers
        self._subscriptions = {
            "payment.completed": self.handle,
            "payment.failed": self.handle,
            "payment.unknown": self.handle,
        }
        for event_name, handler in self._subscriptions.items():
            self.event_bus.subscribe(event_name, handler)

    async def handle(self, payload: Mapping[str, Any]) -> None:
        event_type = str(payload.get("event_type", ""))
        if event_type not in self._subscriptions:
            # Publisher may supply the event name separately; callers can set
            # event_type in the payload for a portable event envelope.
            event_type = str(payload.get("_event_name", ""))
        if not event_type:
            raise ValueError("Notification event payload must include event_type")
        db = self.session_factory()
        try:
            service = NotificationService(db, self.providers)
            await service.notify_payment_outcome(event_type, payload)
        finally:
            db.close()

    def close(self) -> None:
        for event_name, handler in self._subscriptions.items():
            self.event_bus.unsubscribe(event_name, handler)
