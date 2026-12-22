"""Notification provider interfaces and deterministic mock providers."""

from collections import deque
from collections.abc import Iterable
from dataclasses import dataclass
from typing import Protocol


@dataclass(frozen=True)
class DeliveryResult:
    delivered: bool
    provider_reference: str | None = None
    error: str | None = None


class NotificationProvider(Protocol):
    async def send(self, recipient: str, message: str) -> DeliveryResult:
        """Send one message and return the provider outcome."""


class MockNotificationProvider:
    """Fake provider whose outcomes are consumed in order during tests/demos."""

    def __init__(
        self,
        outcomes: Iterable[bool] | None = None,
        *,
        default_success: bool = True,
        provider_name: str = "mock",
    ) -> None:
        self.outcomes = deque(outcomes or [])
        self.default_success = default_success
        self.provider_name = provider_name
        self.sent_messages: list[tuple[str, str]] = []

    async def send(self, recipient: str, message: str) -> DeliveryResult:
        self.sent_messages.append((recipient, message))
        success = self.outcomes.popleft() if self.outcomes else self.default_success
        if success:
            return DeliveryResult(
                delivered=True,
                provider_reference=f"{self.provider_name}-{len(self.sent_messages)}",
            )
        return DeliveryResult(
            delivered=False, error=f"{self.provider_name} unavailable"
        )


class MockSMSProvider(MockNotificationProvider):
    def __init__(
        self,
        outcomes: Iterable[bool] | None = None,
        *,
        force_failure: bool = False,
        **kwargs,
    ) -> None:
        if force_failure:
            outcomes = ()
            kwargs["default_success"] = False
        super().__init__(outcomes, provider_name="mock-sms", **kwargs)


class MockPushProvider(MockNotificationProvider):
    def __init__(self, outcomes: Iterable[bool] | None = None, **kwargs) -> None:
        super().__init__(outcomes, provider_name="mock-push", **kwargs)


class MockEmailProvider(MockNotificationProvider):
    def __init__(self, outcomes: Iterable[bool] | None = None, **kwargs) -> None:
        super().__init__(outcomes, provider_name="mock-email", **kwargs)
