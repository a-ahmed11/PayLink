"""AquaCo SOAP-style XML mock server."""

import asyncio
import os
import random
from decimal import Decimal, InvalidOperation
from xml.etree import ElementTree as ET

from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException, Request, Response

load_dotenv()

app = FastAPI(title="AquaCo Mock", version="1.0.0")
_payments: dict[str, dict[str, str]] = {}
DEFAULT_BILL_AMOUNT = Decimal("100.00")


def _values(xml_body: bytes) -> tuple[str, dict[str, str]]:
    try:
        root = ET.fromstring(xml_body)
    except ET.ParseError as exc:
        raise HTTPException(status_code=400, detail="Invalid XML") from exc
    operation = ""
    values: dict[str, str] = {}
    for element in root.iter():
        if element is not root and len(element) == 0 and element.text:
            values[element.tag.split("}")[-1]] = element.text.strip()
        if element.tag.split("}")[-1] in {
            "InquiryRequest",
            "PaymentRequest",
            "StatusRequest",
        }:
            operation = element.tag.split("}")[-1]
    return operation, values


def _xml_response(fields: dict[str, str]) -> Response:
    root = ET.Element("Envelope")
    body = ET.SubElement(root, "Body")
    result = ET.SubElement(body, "Response")
    for key, value in fields.items():
        ET.SubElement(result, key).text = value
    return Response(
        content=ET.tostring(root, encoding="utf-8"),
        media_type="text/xml",
    )


@app.get("/health")
def health():
    return {"status": "ok", "biller": "AquaCo"}


@app.post("/soap")
async def soap_endpoint(request: Request):
    operation, values = _values(await request.body())
    configured_delay = os.getenv("AQUACO_MOCK_DELAY_SECONDS")
    delay_seconds = (
        max(0.0, min(float(configured_delay), 4.0))
        if configured_delay is not None
        else random.uniform(2.0, 4.0)
    )
    if delay_seconds:
        await asyncio.sleep(delay_seconds)
    if operation == "InquiryRequest":
        account = values.get("AccountNumber", "")
        if not account:
            raise HTTPException(status_code=422, detail="AccountNumber is required")
        return _xml_response(
            {
                "ResponseCode": "00",
                "Status": "success",
                "BillReference": f"A-{account}",
                "DueAmount": format(DEFAULT_BILL_AMOUNT, ".2f"),
                "Message": "Water bill retrieved",
            }
        )

    if operation == "PaymentRequest":
        reference = values.get("PaymentReference", "")
        account = values.get("AccountNumber", "")
        try:
            amount = Decimal(values.get("PaymentAmount", ""))
        except InvalidOperation as exc:
            raise HTTPException(
                status_code=422, detail="Invalid PaymentAmount"
            ) from exc
        if not reference or not account or amount <= 0:
            raise HTTPException(status_code=422, detail="Invalid payment request")
        if reference in _payments:
            result = _payments[reference]
        elif amount > DEFAULT_BILL_AMOUNT:
            result = {
                "ResponseCode": "OVER_BILL_AMOUNT",
                "Status": "failed",
                "Message": "Payment amount exceeds the outstanding bill amount",
            }
            _payments[reference] = result
        else:
            result = {
                "ResponseCode": "00",
                "Status": "success",
                "BillerReference": f"A-{reference}",
                "Message": "Water bill payment completed",
            }
            _payments[reference] = result
        return _xml_response(result)

    if operation == "StatusRequest":
        reference = values.get("PaymentReference", "")
        result = _payments.get(
            reference,
            {
                "ResponseCode": "NOT_FOUND",
                "Status": "failed",
                "Message": "Payment reference not found",
            },
        )
        return _xml_response(result)

    raise HTTPException(status_code=422, detail="Unsupported SOAP operation")


def reset_mock_state() -> None:
    _payments.clear()
