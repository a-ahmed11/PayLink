"""Command Pattern and policy for querying Unknown biller payments again."""

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Mapping, Any

from app.integrations.biller_factory import BillerFactory

UNKNOWN_STATUS_RETRY_MINUTES = (1, 5, 15)


@dataclass(frozen=True)
class RetryAttempt:
    attempt_number: int
    delay_minutes: int
    scheduled_at: datetime


class UnknownPaymentRetryPolicy:
    """Plan up to three status queries after a live-biller timeout.

    The brief provides the 1/5/15 minute retry values but does not specify
    whether they are cumulative or absolute offsets. This implementation treats
    them as offsets from the time the payment first became Unknown; confirm that
    interpretation with the team before wiring a scheduler.
    """

    delays_minutes = UNKNOWN_STATUS_RETRY_MINUTES

    @classmethod
    def plan(cls, unknown_since: datetime) -> tuple[RetryAttempt, ...]:
        if unknown_since.tzinfo is None:
            unknown_since = unknown_since.replace(tzinfo=timezone.utc)
        return tuple(
            RetryAttempt(
                attempt_number=index,
                delay_minutes=delay,
                scheduled_at=unknown_since + timedelta(minutes=delay),
            )
            for index, delay in enumerate(cls.delays_minutes, start=1)
        )

    @classmethod
    def next_delay(cls, completed_retries: int) -> int | None:
        if completed_retries < 0:
            raise ValueError("completed_retries cannot be negative")
        if completed_retries >= len(cls.delays_minutes):
            return None
        return cls.delays_minutes[completed_retries]


@dataclass
class QueryBillerStatusCommand:
    """Encapsulate one safe status query; it never submits another payment."""

    factory: BillerFactory
    biller_name: str
    payment_reference: str

    async def execute(self) -> Mapping[str, Any]:
        adapter = self.factory.create(self.biller_name)
        return await adapter.query_status(self.payment_reference)
