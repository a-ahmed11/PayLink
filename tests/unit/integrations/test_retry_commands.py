import asyncio
from datetime import datetime, timezone

from typing import Any, Mapping

from app.integrations.base_adapter import BillerAdapter
from app.integrations.biller_factory import BillerFactory
from app.integrations.retry_commands import (
    QueryBillerStatusCommand,
    UnknownPaymentRetryPolicy,
)


class FakeBillerAdapter(BillerAdapter):
    async def inquire(self, request: Mapping[str, Any]) -> Mapping[str, Any]:
        return {"operation": "inquire", "request": dict(request)}

    async def pay(self, request: Mapping[str, Any]) -> Mapping[str, Any]:
        return {"operation": "pay", "request": dict(request)}

    async def query_status(self, payment_ref: str) -> Mapping[str, Any]:
        return {"operation": "query_status", "payment_ref": payment_ref}


def test_unknown_payment_retry_policy_uses_one_five_and_fifteen_minutes():
    started = datetime(2026, 12, 14, 10, 0, tzinfo=timezone.utc)
    plan = UnknownPaymentRetryPolicy.plan(started)
    assert [item.delay_minutes for item in plan] == [1, 5, 15]
    assert [item.scheduled_at.minute for item in plan] == [1, 5, 15]
    assert UnknownPaymentRetryPolicy.next_delay(0) == 1
    assert UnknownPaymentRetryPolicy.next_delay(1) == 5
    assert UnknownPaymentRetryPolicy.next_delay(2) == 15
    assert UnknownPaymentRetryPolicy.next_delay(3) is None


def test_query_biller_status_command_only_queries_and_does_not_submit_payment():
    async def run():
        adapter = FakeBillerAdapter()
        factory = BillerFactory({"electroco": adapter})
        command = QueryBillerStatusCommand(factory, "ElectroCo", "PAY-1")
        result = await command.execute()
        assert result == {"operation": "query_status", "payment_ref": "PAY-1"}

    asyncio.run(run())
