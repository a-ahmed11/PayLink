"""TopUpNet REST adapter; final outcomes arrive asynchronously by callback."""

from collections.abc import Mapping
from decimal import Decimal, InvalidOperation
from typing import Any

import httpx

from app.integrations.base_adapter import (
    BillerOperationNotSupportedError,
    BillerProtocolError,
    BillerValidationError,
)
from app.integrations.http import HttpBillerAdapter


class TopUpNetAdapter(HttpBillerAdapter):
    """Submit mobile top-ups and query their eventual status."""

    def __init__(
        self,
        base_url: str,
        *,
        timeout: float = 10.0,
        client: httpx.AsyncClient | None = None,
    ) -> None:
        super().__init__(base_url, timeout=timeout, client=client)

    async def inquire(self, request: Mapping[str, Any]) -> Mapping[str, Any]:
        raise BillerOperationNotSupportedError(
            "TopUpNet does not define a separate bill inquiry in the project brief"
        )

    async def pay(self, request: Mapping[str, Any]) -> Mapping[str, Any]:
        payment_reference = request.get("payment_reference")
        phone_number = request.get("phone_number")
        amount_value = request.get("amount")
        if not isinstance(payment_reference, str) or not payment_reference.strip():
            raise BillerValidationError(
                "'payment_reference' must be a non-empty string"
            )
        if not isinstance(phone_number, str) or not phone_number.strip():
            raise BillerValidationError("'phone_number' must be a non-empty string")
        try:
            amount = Decimal(str(amount_value))
        except (InvalidOperation, TypeError, ValueError) as exc:
            raise BillerValidationError(
                "'amount' must be a valid decimal amount"
            ) from exc
        if not amount.is_finite() or amount <= 0 or amount.as_tuple().exponent < -2:
            raise BillerValidationError(
                "'amount' must be positive with at most 2 decimals"
            )
        response = await self.request(
            "POST",
            "/topups",
            json={
                "payment_reference": payment_reference.strip(),
                "phone_number": phone_number.strip(),
                "amount": format(amount.quantize(Decimal("0.01")), ".2f"),
            },
        )
        payload = self.parse_json(response)
        provider_status = str(payload.get("status", "")).casefold()
        if provider_status not in {"accepted", "success", "failed"}:
            raise BillerProtocolError("TopUpNet returned an unsupported status")
        # The brief says the first response is accepted; the final outcome is a callback.
        normalized = (
            "SENT_TO_BILLER"
            if provider_status == "accepted"
            else provider_status.upper()
        )
        return {
            "status": normalized,
            "payment_reference": payment_reference.strip(),
            "biller_reference": payload.get("biller_reference"),
            "message": payload.get("message", "Top-up request accepted"),
        }

    async def query_status(self, payment_ref: str) -> Mapping[str, Any]:
        if not isinstance(payment_ref, str) or not payment_ref.strip():
            raise BillerValidationError("payment_ref must be a non-empty string")
        response = await self.request("GET", f"/topups/{payment_ref.strip()}")
        payload = self.parse_json(response)
        status = str(payload.get("status", "")).casefold()
        mapping = {
            "accepted": "SENT_TO_BILLER",
            "pending": "PENDING",
            "success": "SUCCESS",
            "completed": "SUCCESS",
            "failed": "FAILED",
        }
        if status not in mapping:
            raise BillerProtocolError(f"Unknown TopUpNet status: {status}")
        return {
            "status": mapping[status],
            "payment_reference": payment_ref.strip(),
            "biller_reference": payload.get("biller_reference"),
            "message": payload.get("message", "Status retrieved"),
        }
