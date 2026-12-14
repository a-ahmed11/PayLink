"""Factory/registry for selecting the correct biller adapter."""

from collections.abc import Mapping

from .base_adapter import BillerAdapter


class UnsupportedBillerError(ValueError):
    """Raised when no adapter has been registered for a biller name."""


class BillerFactory:
<<<<<<< Updated upstream
=======
    

>>>>>>> Stashed changes
    def __init__(self, adapters: Mapping[str, BillerAdapter] | None = None) -> None:
        self._adapters: dict[str, BillerAdapter] = {}
        if adapters:
            for biller_name, adapter in adapters.items():
                self.register(biller_name, adapter)

    @staticmethod
    def _normalize_name(biller_name: str) -> str:
        if not isinstance(biller_name, str) or not biller_name.strip():
            raise ValueError("biller_name must be a non-empty string")
        return biller_name.strip().casefold()

    def register(self, biller_name: str, adapter: BillerAdapter) -> None:
        """Register or replace an adapter under a normalized biller name."""
        name = self._normalize_name(biller_name)
        if not isinstance(adapter, BillerAdapter):
            raise TypeError("adapter must implement BillerAdapter")
        self._adapters[name] = adapter

    def create(self, biller_name: str) -> BillerAdapter:
        """Return the registered adapter or raise a clear error."""
        name = self._normalize_name(biller_name)
        try:
            return self._adapters[name]
        except KeyError as exc:
            raise UnsupportedBillerError(
                f"No adapter registered for biller '{biller_name}'."
            ) from exc

    def registered_billers(self) -> tuple[str, ...]:
        """Return registered biller names in normalized form."""
        return tuple(sorted(self._adapters))
