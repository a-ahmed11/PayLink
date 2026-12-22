"""AquaCo SOAP-style XML adapter for the PayLink mock contract."""

from collections.abc import Mapping
from decimal import Decimal, InvalidOperation
from typing import Any
from xml.etree import ElementTree as ET

import httpx

from app.integrations.base_adapter import BillerProtocolError, BillerValidationError
from app.integrations.http import HttpBillerAdapter


class AquaCoAdapter(HttpBillerAdapter):
    """Translate PayLink requests to AquaCo's SOAP-style XML over HTTP."""

    OVERPAYMENT_CODES = {"OVER_BILL_AMOUNT", "AMOUNT_EXCEEDS_BILL", "AQC-OVER-01"}
    KNOWN_FAILURE_CODES = OVERPAYMENT_CODES | {
        "NOT_FOUND",
        "INVALID_ACCOUNT",
        "DECLINED",
        "BILLER_DECLINED",
    }

    def __init__(
        self,
        base_url: str,
        *,
        endpoint: str = "/soap",
        timeout: float = 10.0,
        client: httpx.AsyncClient | None = None,
    ) -> None:
        super().__init__(
            base_url,
            timeout=timeout,
            client=client,
            headers={"Content-Type": "text/xml; charset=utf-8"},
        )
        self.endpoint = endpoint

    @staticmethod
    def _text(request: Mapping[str, Any], key: str) -> str:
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
        if not amount.is_finite() or amount <= 0 or amount.as_tuple().exponent < -2:
            raise BillerValidationError(
                "'amount' must be positive with at most 2 decimals"
            )
        return amount.quantize(Decimal("0.01"))

    @staticmethod
    def _build_xml(operation: str, fields: Mapping[str, Any]) -> str:
        envelope = ET.Element("Envelope")
        body = ET.SubElement(envelope, "Body")
        operation_element = ET.SubElement(body, operation)
        for name, value in fields.items():
            ET.SubElement(operation_element, name).text = str(value)
        return ET.tostring(envelope, encoding="unicode")

    @staticmethod
    def _parse_xml(content: bytes) -> dict[str, str]:
        try:
            root = ET.fromstring(content)
        except ET.ParseError as exc:
            raise BillerProtocolError("AquaCo response was not valid XML") from exc
        values: dict[str, str] = {}
        for element in root.iter():
            if element is not root and len(element) == 0 and element.text:
                values[element.tag.split("}")[-1]] = element.text.strip()
        return values

    @staticmethod
    def _status(code: str, explicit_status: str | None = None) -> str:
        if code in AquaCoAdapter.OVERPAYMENT_CODES:
            return "FAILED"
        if explicit_status:
            normalized = explicit_status.casefold()
            if normalized in {"success", "paid", "completed"}:
                return "SUCCESS"
            if normalized in {"failed", "rejected"}:
                return "FAILED"
            if normalized in {"pending", "accepted"}:
                return "PENDING"
        if code in {"00", "0", "SUCCESS"}:
            return "SUCCESS"
        if code in {"PENDING", "01"}:
            return "PENDING"
        if code in AquaCoAdapter.KNOWN_FAILURE_CODES:
            return "FAILED"
        raise BillerProtocolError(f"Unknown AquaCo response code: {code or '<empty>'}")

    async def _send(self, operation: str, fields: Mapping[str, Any]) -> dict[str, str]:
        xml_body = self._build_xml(operation, fields)
        response = await self.request("POST", self.endpoint, content=xml_body)
        return self._parse_xml(response.content)

    async def inquire(self, request: Mapping[str, Any]) -> Mapping[str, Any]:
        account_number = self._text(request, "account_number")
        response = await self._send("InquiryRequest", {"AccountNumber": account_number})
        code = response.get("ResponseCode", "")
        amount_text = response.get("DueAmount")
        if amount_text is None:
            raise BillerProtocolError("AquaCo inquiry omitted DueAmount")
        amount = self._amount(amount_text)
        return {
            "status": self._status(code, response.get("Status")),
            "account_number": account_number,
            "biller_reference": response.get("BillReference"),
            "bill_amount": amount,
            "error_code": code or None,
            "message": response.get("Message", "Inquiry completed"),
        }

    async def pay(self, request: Mapping[str, Any]) -> Mapping[str, Any]:
        payment_reference = self._text(request, "payment_reference")
        account_number = self._text(request, "account_number")
        amount = self._amount(request.get("amount"))
        response = await self._send(
            "PaymentRequest",
            {
                "PaymentReference": payment_reference,
                "AccountNumber": account_number,
                "PaymentAmount": format(amount, ".2f"),
            },
        )
        code = response.get("ResponseCode", "")
        status = self._status(code, response.get("Status"))
        message = response.get("Message", "Payment request processed")
        if code in self.OVERPAYMENT_CODES:
            message = "Payment amount exceeds the outstanding bill amount"
        return {
            "status": status,
            "payment_reference": payment_reference,
            "biller_reference": response.get("BillerReference"),
            "amount": amount,
            "error_code": code or None,
            "message": message,
        }

    async def query_status(self, payment_ref: str) -> Mapping[str, Any]:
        reference = self._text({"payment_reference": payment_ref}, "payment_reference")
        response = await self._send("StatusRequest", {"PaymentReference": reference})
        code = response.get("ResponseCode", "")
        return {
            "status": self._status(code, response.get("Status")),
            "payment_reference": reference,
            "message": response.get("Message", "Status retrieved"),
        }
