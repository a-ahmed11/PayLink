"""Common contracts and exceptions for external biller integrations."""

from abc import ABC, abstractmethod
from typing import Any, Mapping


class BillerIntegrationError(Exception):
    """Base exception for errors raised while communicating with a biller."""


class BillerValidationError(BillerIntegrationError, ValueError):
    """The local request failed a biller adapter's input validation."""


class BillerNotConfiguredError(BillerIntegrationError):
    """Raised when a biller adapter is missing required configuration."""


class BillerTimeoutError(BillerIntegrationError):
    """A live biller did not answer within the configured timeout.

    Payment Processing should map this outcome to ``Unknown`` and keep the
    customer's funds held; a timeout is not proof that the biller rejected it.
    """


class BillerProtocolError(BillerIntegrationError):
    """The biller returned an invalid or unexpected response."""


class BillerOperationNotSupportedError(BillerIntegrationError):
    """The selected biller does not support the requested operation."""


class BillerAdapter(ABC):
    """Interface implemented by every concrete biller adapter.

    Concrete adapters translate PayLink's internal request/response contract
    into the external biller's protocol and payload format.
    """

    @abstractmethod
    async def inquire(self, request: Mapping[str, Any]) -> Mapping[str, Any]:
        """Retrieve bill information from the biller."""
        raise NotImplementedError

    @abstractmethod
    async def pay(self, request: Mapping[str, Any]) -> Mapping[str, Any]:
        """Submit a payment to the biller."""
        raise NotImplementedError

    @abstractmethod
    async def query_status(self, payment_ref: str) -> Mapping[str, Any]:
        """Query the status of a previously submitted payment."""
        raise NotImplementedError
