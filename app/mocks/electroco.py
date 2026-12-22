"""ElectroCo mock REST server for local development and adapter tests.

This is a project-owned sample contract; it is not a real third-party endpoint.
"""

import asyncio
import hashlib
import hmac
import json
import os
from decimal import Decimal

from dotenv import load_dotenv
from fastapi import FastAPI, Header, HTTPException, Request
from pydantic import BaseModel, Field

load_dotenv()

app = FastAPI(title="ElectroCo Mock", version="2.0.0")
_payments: dict[str, dict] = {}


class InquiryRequest(BaseModel):
    meter_number: str = Field(min_length=1)


class PaymentRequest(BaseModel):
    payment_reference: str = Field(min_length=1)
    meter_number: str = Field(min_length=1)
    amount: Decimal = Field(gt=0)


def _v2_signature(method: str, path: str, body: bytes, secret: str) -> str:
    canonical = method.upper().encode() + b"\n" + path.encode() + b"\n" + body
    return hmac.new(secret.encode(), canonical, hashlib.sha256).hexdigest()


async def _verify_v2(request: Request, supplied_signature: str | None) -> bytes:
    secret = os.getenv(
        "ELECTROCO_V2_SIGNING_SECRET", "replace-with-local-electroco-v2-secret"
    )
    body = await request.body()
    expected = _v2_signature(request.method, request.url.path, body, secret)
    if not supplied_signature or not hmac.compare_digest(expected, supplied_signature):
        raise HTTPException(status_code=401, detail="Invalid ElectroCo v2 signature")
    return body


@app.get("/health")
def health():
    return {"status": "ok", "biller": "ElectroCo"}


async def _optional_test_delay(
    request: Request, *, environment_name: str | None = None
) -> None:
    """Mock-only delay control for timeout demonstrations."""
    delay_ms = request.headers.get("X-Mock-Delay-Ms")
    if delay_ms is None and environment_name:
        delay_ms = os.getenv(environment_name)
    if delay_ms:
        try:
            delay = max(0, min(int(delay_ms), 15000))
        except ValueError as exc:
            raise HTTPException(status_code=400, detail="Invalid mock delay") from exc
        await asyncio.sleep(delay / 1000)


@app.post("/v1/inquiry")
async def inquiry(payload: InquiryRequest, request: Request):
    await _optional_test_delay(request)
    if payload.meter_number.casefold() == "not-found":
        raise HTTPException(status_code=404, detail="Meter not found")
    return {
        "status": "success",
        "bill_reference": f"E-{payload.meter_number}",
        "bill_amount": "350.00",
        "message": "Electricity bill retrieved",
    }


@app.post("/v1/payments")
async def pay(payload: PaymentRequest, request: Request):
    await _optional_test_delay(request)
    existing = _payments.get(payload.payment_reference)
    if existing:
        return existing
    if payload.meter_number.casefold() == "fail":
        result = {
            "status": "failed",
            "biller_reference": f"E-{payload.payment_reference}",
            "error_code": "BILLER_DECLINED",
            "message": "ElectroCo rejected the payment",
        }
    else:
        result = {
            "status": "success",
            "biller_reference": f"E-{payload.payment_reference}",
            "message": "Payment accepted by ElectroCo",
        }
    _payments[payload.payment_reference] = result
    return result


@app.get("/v1/payments/{payment_reference}")
async def query_status(payment_reference: str, request: Request):
    await _optional_test_delay(request)
    return _payments.get(
        payment_reference,
        {"status": "unknown", "message": "Payment reference not found"},
    )


@app.post("/v2/inquiry")
async def inquiry_v2(
    request: Request,
    x_request_signature: str | None = Header(default=None),
):
    await _optional_test_delay(request, environment_name="ELECTROCO_V2_MOCK_DELAY_MS")
    body = await _verify_v2(request, x_request_signature)
    try:
        payload = json.loads(body)
        meter = str(payload["meterId"])
    except (ValueError, KeyError, TypeError) as exc:
        raise HTTPException(
            status_code=422, detail="Invalid v2 inquiry payload"
        ) from exc
    if not meter:
        raise HTTPException(status_code=422, detail="meterId is required")
    return {
        "paymentStatus": "success",
        "billReference": f"E2-{meter}",
        "dueAmountPiasters": 35000,
    }


@app.post("/v2/payments")
async def pay_v2(
    request: Request,
    x_request_signature: str | None = Header(default=None),
):
    await _optional_test_delay(request, environment_name="ELECTROCO_V2_MOCK_DELAY_MS")
    body = await _verify_v2(request, x_request_signature)
    try:
        payload = json.loads(body)
        reference = str(payload["clientReference"])
        amount_piasters = int(payload["amountPiasters"])
        meter = str(payload["meterId"])
    except (ValueError, KeyError, TypeError) as exc:
        raise HTTPException(
            status_code=422, detail="Invalid v2 payment payload"
        ) from exc
    if amount_piasters <= 0 or not meter:
        raise HTTPException(status_code=422, detail="Invalid payment values")
    failure_header = request.headers.get("X-Mock-Failure", "")
    force_failure = (
        failure_header.strip().casefold() in {"1", "true", "yes", "fail"}
        or os.getenv("ELECTROCO_V2_MOCK_FAIL", "0").strip().casefold()
        in {"1", "true", "yes", "fail"}
        or meter.casefold() == "fail"
    )
    result = _payments.get(reference)
    if result is None:
        if force_failure:
            result = {
                "paymentStatus": "failed",
                "billReference": f"E2-{reference}",
                "amountPiasters": amount_piasters,
                "errorCode": "BILLER_DECLINED",
                "message": "ElectroCo v2 mock rejected the payment",
            }
        else:
            result = {
                "paymentStatus": "paid",
                "billReference": f"E2-{reference}",
                "amountPiasters": amount_piasters,
                "errorCode": None,
                "message": "Signed v2 payment accepted",
            }
        _payments[reference] = result
    return result


@app.get("/v2/payments/{payment_reference}")
async def query_status_v2(
    payment_reference: str,
    request: Request,
    x_request_signature: str | None = Header(default=None),
):
    await _optional_test_delay(request, environment_name="ELECTROCO_V2_MOCK_DELAY_MS")
    await _verify_v2(request, x_request_signature)
    result = _payments.get(payment_reference)
    if result is None:
        return {"paymentStatus": "unknown"}
    return {
        "paymentStatus": result.get("status", result.get("paymentStatus", "unknown")),
        "billReference": result.get("biller_reference", result.get("billReference")),
        "amountPiasters": result.get("amountPiasters"),
        "errorCode": result.get("errorCode", result.get("error_code")),
        "message": result.get("message", "Status retrieved"),
    }


def reset_mock_state() -> None:
    """Clear in-memory data between local demos/tests."""
    _payments.clear()
