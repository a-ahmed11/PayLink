"""Configurable ElectroCo API v2 adapter.

The assignment only states that v2 renames fields, uses piasters, and signs every
request. It does not publish the exact new field names or signing algorithm. This
adapter therefore implements a documented *provisional mock contract*: field
names are configurable and the default test contract uses HMAC-SHA256.
"""

import hashlib
import hmac
import json
from collections.abc import Mapping
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from typing import Any
from urllib.parse import quote

import httpx

from app.integrations.base_adapter import (
    BillerNotConfiguredError,
    BillerProtocolError,
    BillerValidationError,
)
from app.integrations.http import HttpBillerAdapter


@dataclass(frozen=True)
class ElectroCoV2FieldMap:
    """External v2 field names; replace defaults when the biller contract arrives."""

    meter_number: str = "meterId"
    payment_reference: str = "clientReference"
    amount_piasters: str = "amountPiasters"
    bill_reference: str = "billReference"
    due_amount_piasters: str = "dueAmountPiasters"
    status: str = "paymentStatus"
    error_code: str = "errorCode"


class ElectroCoV2Adapter(HttpBillerAdapter):
    """REST/JSON adapter that signs every v2 request and converts EGP to piasters."""

    def __init__(
        self,
        base_url: str,
        *,
        signing_secret: str,
        field_map: ElectroCoV2FieldMap | None = None,
        timeout: float = 10.0,
        client: httpx.AsyncClient | None = None,
    ) -> None:
        if not signing_secret:
            raise BillerNotConfiguredError("ElectroCo v2 signing_secret is required")
        super().__init__(base_url, timeout=timeout, client=client)
        self.signing_secret = signing_secret.encode("utf-8")
        self.field_map = field_map or ElectroCoV2FieldMap()

    @staticmethod
    def _to_piasters(value: Any) -> int:
        try:
            amount = Decimal(str(value))
        except (InvalidOperation, TypeError, ValueError) as exc:
            raise BillerValidationError(
                "amount must be a valid decimal EGP value"
            ) from exc
        if not amount.is_finite() or amount <= 0 or amount.as_tuple().exponent < -2:
            raise BillerValidationError(
                "amount must be positive with at most 2 decimals"
            )
        return int(amount * 100)

    @staticmethod
    def _from_piasters(value: Any) -> Decimal:
        try:
            piasters = Decimal(str(value))
        except (InvalidOperation, TypeError, ValueError) as exc:
            raise BillerProtocolError("ElectroCo v2 returned invalid piasters") from exc
        if (
            not piasters.is_finite()
            or piasters < 0
            or piasters != piasters.to_integral_value()
        ):
            raise BillerProtocolError(
                "ElectroCo v2 piaster amount must be a non-negative integer"
            )
        return (piasters / Decimal("100")).quantize(Decimal("0.01"))

    def _signature(self, method: str, path: str, body: bytes) -> str:
        canonical = method.upper().encode() + b"\n" + path.encode() + b"\n" + body
        return hmac.new(self.signing_secret, canonical, hashlib.sha256).hexdigest()

    async def _signed_request(
        self, method: str, path: str, payload: Mapping[str, Any] | None = None
    ) -> Mapping[str, Any]:
        body = (
            json.dumps(payload, separators=(",", ":"), sort_keys=True).encode("utf-8")
            if payload is not None
            else b""
        )
        headers = {
            "X-Request-Signature": self._signature(method, path, body),
            "Content-Type": "application/json",
        }
        response = await self.request(
            method,
            path,
            content=body if payload is not None else None,
            headers=headers,
        )
        return self.parse_json(response)

    @staticmethod
    def _status(value: Any) -> str:
        if not isinstance(value, str):
            raise BillerProtocolError("ElectroCo v2 response omitted paymentStatus")
        mapping = {
            "success": "SUCCESS",
            "completed": "SUCCESS",
            "failed": "FAILED",
            "rejected": "FAILED",
            "pending": "PENDING",
            "unknown": "UNKNOWN",
            "paid": "SUCCESS",
        }
        normalized = value.strip().casefold()
        result = mapping.get(normalized)
        if result is None:
            raise BillerProtocolError(f"Unknown ElectroCo v2 status: {value}")
        return result

    async def inquire(self, request: Mapping[str, Any]) -> Mapping[str, Any]:
        meter = request.get("meter_number")
        if not isinstance(meter, str) or not meter.strip():
            raise BillerValidationError("meter_number must be a non-empty string")
        payload = {self.field_map.meter_number: meter.strip()}
        result = await self._signed_request("POST", "/v2/inquiry", payload)
        amount_key = self.field_map.due_amount_piasters
        if amount_key not in result:
            raise BillerProtocolError(f"ElectroCo v2 response omitted {amount_key}")
        return {
            "status": self._status(result.get(self.field_map.status, "success")),
            "meter_number": meter.strip(),
            "biller_reference": result.get(self.field_map.bill_reference),
            "bill_amount": self._from_piasters(result[amount_key]),
        }

    async def pay(self, request: Mapping[str, Any]) -> Mapping[str, Any]:
        reference = request.get("payment_reference")
        meter = request.get("meter_number")
        if not isinstance(reference, str) or not reference.strip():
            raise BillerValidationError("payment_reference must be a non-empty string")
        if not isinstance(meter, str) or not meter.strip():
            raise BillerValidationError("meter_number must be a non-empty string")
        payload = {
            self.field_map.payment_reference: reference.strip(),
            self.field_map.meter_number: meter.strip(),
            self.field_map.amount_piasters: self._to_piasters(request.get("amount")),
        }
        result = await self._signed_request("POST", "/v2/payments", payload)
        return {
            "status": self._status(result.get(self.field_map.status)),
            "payment_reference": reference.strip(),
            "biller_reference": result.get(self.field_map.bill_reference),
            "amount": (
                Decimal(self._to_piasters(request.get("amount"))) / 100
            ).quantize(Decimal("0.01")),
            "error_code": result.get(
                self.field_map.error_code, result.get("error_code")
            ),
            "message": result.get("message", "Payment request processed"),
        }

    async def query_status(self, payment_ref: str) -> Mapping[str, Any]:
        if not isinstance(payment_ref, str) or not payment_ref.strip():
            raise BillerValidationError("payment_ref must be a non-empty string")
        path = f"/v2/payments/{quote(payment_ref.strip(), safe='')}"
        result = await self._signed_request("GET", path)
        return {
            "status": self._status(result.get(self.field_map.status)),
            "payment_reference": payment_ref.strip(),
            "biller_reference": result.get(self.field_map.bill_reference),
            "error_code": result.get(
                self.field_map.error_code, result.get("error_code")
            ),
            "message": result.get("message", "Status retrieved"),
            **(
                {"amount": self._from_piasters(result["amountPiasters"])}
                if "amountPiasters" in result
                else {}
            ),
        }
