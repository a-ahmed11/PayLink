from collections.abc import Mapping
from typing import Any

import pytest

from app.integrations.base_adapter import BillerAdapter
from app.integrations.biller_factory import BillerFactory, UnsupportedBillerError


class FakeBillerAdapter(BillerAdapter):
    """Small test adapter; it does not contact an external server."""

    async def inquire(self, request: Mapping[str, Any]) -> Mapping[str, Any]:
        return {"operation": "inquire", "request": dict(request)}

    async def pay(self, request: Mapping[str, Any]) -> Mapping[str, Any]:
        return {"operation": "pay", "request": dict(request)}

    async def query_status(self, payment_ref: str) -> Mapping[str, Any]:
        return {"operation": "query_status", "payment_ref": payment_ref}


def test_factory_returns_registered_adapter() -> None:
    adapter = FakeBillerAdapter()
    factory = BillerFactory({"electroco": adapter})

    assert factory.create("electroco") is adapter


def test_factory_is_case_and_whitespace_insensitive() -> None:
    adapter = FakeBillerAdapter()
    factory = BillerFactory({"ElectroCo": adapter})

    assert factory.create("  ELECTROCO  ") is adapter


def test_factory_raises_for_unsupported_biller() -> None:
    factory = BillerFactory()

    with pytest.raises(UnsupportedBillerError, match="aquaco"):
        factory.create("aquaco")


def test_factory_rejects_empty_biller_name() -> None:
    factory = BillerFactory()

    with pytest.raises(ValueError, match="non-empty"):
        factory.create("   ")


def test_factory_can_register_a_new_biller_without_changing_factory_code() -> None:
    factory = BillerFactory()
    new_adapter = FakeBillerAdapter()

    factory.register("newbiller", new_adapter)

    assert factory.create("newbiller") is new_adapter
    assert factory.registered_billers() == ("newbiller",)
