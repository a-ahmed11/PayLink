"""Small event bus with in-process mode for tests and RabbitMQ mode for Compose.

The default backend remains in-process so unit tests do not need Docker.
Set EVENT_BUS_BACKEND=rabbitmq in the deployed Compose stack to use durable queues.
"""

import inspect
import json
import logging
import os
from collections import defaultdict
from collections.abc import Awaitable, Callable, Mapping
from typing import Any

logger = logging.getLogger(__name__)
EventHandler = Callable[[Mapping[str, Any]], Any | Awaitable[Any]]


class AsyncEventBus:
    def __init__(self) -> None:
        self._subscribers: dict[str, list[EventHandler]] = defaultdict(list)
        self.last_errors: list[str] = []
        self.backend = os.getenv("EVENT_BUS_BACKEND", "memory").strip().casefold()
        self.rabbitmq_url = os.getenv(
            "RABBITMQ_URL", "amqp://guest:guest@localhost:5672/"
        )
        self._connection = None
        self._channel = None
        self._exchange = None
        self._ready = False

    def subscribe(self, event_name: str, handler: EventHandler) -> None:
        if not event_name or not event_name.strip():
            raise ValueError("event_name must be non-empty")
        if handler not in self._subscribers[event_name]:
            self._subscribers[event_name].append(handler)

    def unsubscribe(self, event_name: str, handler: EventHandler) -> None:
        if handler in self._subscribers.get(event_name, []):
            self._subscribers[event_name].remove(handler)

    async def start(self) -> None:
        """Connect to RabbitMQ and create one durable queue per subscribed event."""
        if self.backend != "rabbitmq" or self._ready:
            return
        try:
            import aio_pika
        except ImportError as exc:
            raise RuntimeError(
                "RabbitMQ mode requires aio-pika. Install requirements.txt."
            ) from exc

        self._connection = await aio_pika.connect_robust(self.rabbitmq_url)
        self._channel = await self._connection.channel()
        await self._channel.set_qos(prefetch_count=10)
        self._exchange = await self._channel.declare_exchange(
            "paylink.events", aio_pika.ExchangeType.DIRECT, durable=True
        )

        for event_name in self._subscribers:
            queue = await self._channel.declare_queue(
                f"paylink.{event_name}", durable=True
            )
            await queue.bind(self._exchange, routing_key=event_name)
            await queue.consume(self._consumer_for(event_name))
        self._ready = True
        logger.info(
            "RabbitMQ event bus connected; %s queues ready", len(self._subscribers)
        )

    def _consumer_for(self, event_name: str):
        import aio_pika

        async def consume(message: aio_pika.IncomingMessage) -> None:
            async with message.process(requeue=False):
                payload = json.loads(message.body.decode("utf-8"))
                payload.setdefault("_event_name", event_name)
                for handler in tuple(self._subscribers.get(event_name, [])):
                    try:
                        result = handler(payload)
                        if inspect.isawaitable(result):
                            await result
                    except Exception:
                        # The message is acknowledged after handler execution.
                        # Business processing logs its own failures; payment
                        # completion must not be rolled back by notification errors.
                        logger.exception("Event handler failed for %s", event_name)

        return consume

    async def publish(self, event_name: str, payload: Mapping[str, Any]) -> int:
        event_payload = dict(payload)
        event_payload.setdefault("_event_name", event_name)

        if self.backend == "rabbitmq":
            if not self._ready or self._exchange is None:
                raise RuntimeError("RabbitMQ event bus is not connected")
            import aio_pika

            message = aio_pika.Message(
                body=json.dumps(event_payload, default=str).encode("utf-8"),
                delivery_mode=aio_pika.DeliveryMode.PERSISTENT,
                content_type="application/json",
            )
            await self._exchange.publish(message, routing_key=event_name)
            return len(self._subscribers.get(event_name, []))

        delivered = 0
        for handler in tuple(self._subscribers.get(event_name, [])):
            try:
                result = handler(event_payload)
                if inspect.isawaitable(result):
                    await result
                delivered += 1
            except Exception as exc:
                message = f"{event_name}: {type(exc).__name__}: {exc}"
                self.last_errors.append(message)
                logger.exception("Event subscriber failed: %s", message)
        return delivered

    async def close(self) -> None:
        if self._connection is not None:
            await self._connection.close()
        self._connection = None
        self._channel = None
        self._exchange = None
        self._ready = False

    def clear(self) -> None:
        self._subscribers.clear()
        self.last_errors.clear()


event_bus = AsyncEventBus()
