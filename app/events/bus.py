"""In-process asynchronous event bus (replaceable by a broker in deployment)."""

import inspect
import logging
from collections import defaultdict
from collections.abc import Awaitable, Callable, Mapping
from typing import Any

logger = logging.getLogger(__name__)
EventHandler = Callable[[Mapping[str, Any]], Any | Awaitable[Any]]


class AsyncEventBus:
    """Minimal Observer-style publisher/subscriber registry.

    Handler failures are logged and collected instead of being raised into the
    business operation that published the event. A production broker should
    provide durable delivery and dead-letter handling.
    """

    def __init__(self) -> None:
        self._subscribers: dict[str, list[EventHandler]] = defaultdict(list)
        self.last_errors: list[str] = []

    def subscribe(self, event_name: str, handler: EventHandler) -> None:
        if not event_name or not event_name.strip():
            raise ValueError("event_name must be non-empty")
        if handler not in self._subscribers[event_name]:
            self._subscribers[event_name].append(handler)

    def unsubscribe(self, event_name: str, handler: EventHandler) -> None:
        if handler in self._subscribers.get(event_name, []):
            self._subscribers[event_name].remove(handler)

    async def publish(self, event_name: str, payload: Mapping[str, Any]) -> int:
        delivered = 0
        event_payload = dict(payload)
        event_payload.setdefault("_event_name", event_name)
        for handler in tuple(self._subscribers.get(event_name, [])):
            try:
                result = handler(event_payload)
                if inspect.isawaitable(result):
                    await result
                delivered += 1
            except Exception as exc:  # Keep notification failure separate from payment.
                message = f"{event_name}: {type(exc).__name__}: {exc}"
                self.last_errors.append(message)
                logger.exception("Event subscriber failed: %s", message)
        return delivered

    def clear(self) -> None:
        self._subscribers.clear()
        self.last_errors.clear()


event_bus = AsyncEventBus()
