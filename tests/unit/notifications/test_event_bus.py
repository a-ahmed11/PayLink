import asyncio

from app.events.bus import AsyncEventBus


def test_event_bus_notifies_subscribers_and_adds_event_name():
    async def run():
        bus = AsyncEventBus()
        received = []

        async def handler(payload):
            received.append(payload)

        bus.subscribe("payment.completed", handler)
        count = await bus.publish("payment.completed", {"payment_reference": "1"})
        assert count == 1
        assert received[0]["_event_name"] == "payment.completed"

    asyncio.run(run())


def test_event_bus_subscriber_failure_does_not_escape_to_publisher():
    async def run():
        bus = AsyncEventBus()

        async def broken(_payload):
            raise RuntimeError("provider unavailable")

        bus.subscribe("payment.completed", broken)
        count = await bus.publish("payment.completed", {})
        assert count == 0
        assert len(bus.last_errors) == 1

    asyncio.run(run())
