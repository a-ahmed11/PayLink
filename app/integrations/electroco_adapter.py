"""ElectroCo REST/JSON adapter for the PayLink mock contract.

The assignment specifies REST/JSON and meter-number inquiry but does not publish
real endpoint paths or payload field names. The paths/fields below are therefore
our documented mock contract, not claims about a real ElectroCo API.
"""

from collections.abc import Mapping
from decimal import Decimal, InvalidOperation
from typing import Any

import httpx

from app.integrations.base_adapter import BillerProtocolError, BillerValidationError
from app.integrations.http import HttpBillerAdapter


class ElectroCoAdapter(HttpBillerAdapter):
    """Communicate with ElectroCo using the Phase 2 mock REST/JSON contract."""

    def __init__(
        self,
        base_url: str,
        *,
        timeout: float = 10.0,
        client: httpx.AsyncClient | None = None,
        headers: Mapping[str, str] | None = None,
    ) -> None:
        super().__init__(base_url, timeout=timeout, client=client, headers=headers)

    @staticmethod
    def _required_text(request: Mapping[str, Any], key: str) -> str:
        value = request.get(key)
        if not isinstance(value, str) or not value.strip():
            raise BillerValidationError(f"'{key}' must be a non-empty string")
        return value.strip()

    @staticmethod
    def _amount(value: Any) -> Decimal:
        try:
            amount = Decimal(str(value))
        except (InvalidOperation, TypeError, ValueError) as exc:
            raise BillerValidationError(
                "'amount' must be a valid decimal amount"
            ) from exc
        if not amount.is_finite() or amount <= 0:
            raise BillerValidationError("'amount' must be greater than zero")
        if amount.as_tuple().exponent < -2:
            raise BillerValidationError(
                "'amount' must have no more than 2 decimal places"
            )
        return amount.quantize(Decimal("0.01"))

    @staticmethod
    def _normalize_status(value: Any) -> str:
        if not isinstance(value, str):
            raise BillerProtocolError("ElectroCo response is missing a string status")
        normalized = value.strip().casefold()
        mapping = {
            "success": "SUCCESS",
            "paid": "SUCCESS",
            "completed": "SUCCESS",
            "failed": "FAILED",
            "rejected": "FAILED",
            "pending": "PENDING",
            "unknown": "UNKNOWN",
        }
        if normalized not in mapping:
            raise BillerProtocolError(f"Unknown ElectroCo status: {value}")
        return mapping[normalized]

    async def inquire(self, request: Mapping[str, Any]) -> Mapping[str, Any]:
        meter_number = self._required_text(request, "meter_number")
        response = await self.request(
            "POST", "/v1/inquiry", json={"meter_number": meter_number}
        )
        payload = self.parse_json(response)
        try:
            amount = self._amount(payload["bill_amount"])
        except KeyError as exc:
            raise BillerProtocolError("ElectroCo inquiry omitted bill_amount") from exc
        return {
            "status": self._normalize_status(payload.get("status", "success")),
            "meter_number": meter_number,
            "biller_reference": payload.get("bill_reference"),
            "bill_amount": amount,
            "message": payload.get("message", "Inquiry completed"),
        }

    async def pay(self, request: Mapping[str, Any]) -> Mapping[str, Any]:
        payment_reference = self._required_text(request, "payment_reference")
        meter_number = self._required_text(request, "meter_number")
        amount = self._amount(request.get("amount"))
        response = await self.request(
            "POST",
            "/v1/payments",
            json={
                "payment_reference": payment_reference,
                "meter_number": meter_number,
                "amount": format(amount, ".2f"),
            },
        )
        payload = self.parse_json(response)
        return {
            "status": self._normalize_status(payload.get("status")),
            "payment_reference": payment_reference,
            "biller_reference": payload.get("biller_reference"),
            "amount": amount,
            "error_code": payload.get("error_code"),
            "message": payload.get("message", "Payment request processed"),
        }

    async def query_status(self, payment_ref: str) -> Mapping[str, Any]:
        payment_reference = self._required_text(
            {"payment_reference": payment_ref}, "payment_reference"
        )
        response = await self.request("GET", f"/v1/payments/{payment_reference}")
        payload = self.parse_json(response)
        return {
            "status": self._normalize_status(payload.get("status")),
            "payment_reference": payment_reference,
            "biller_reference": payload.get("biller_reference"),
            "message": payload.get("message", "Status retrieved"),
        }
