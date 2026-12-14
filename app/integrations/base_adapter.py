from abc import ABC, abstractmethod
<<<<<<< Updated upstream
from collections.abc import Mapping
from typing import Any
=======
from typing import Any, Mapping
>>>>>>> Stashed changes


class BillerIntegrationError(Exception):
    """Base exception for errors raised by a biller integration."""


class BillerNotConfiguredError(BillerIntegrationError):
    """Raised when an adapter has not yet been configured with its contract."""


class BillerAdapter(ABC):
    """Common interface implemented by ElectroCo, AquaCo and TopUpNet adapters.

    Implementations are expected to translate between PayLink's agreed internal
    contract and the specific external biller's protocol and payload format.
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
