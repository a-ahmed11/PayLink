"""TopUpNet REST mock server with a controllable asynchronous callback."""

import hashlib
import hmac
import json
import os
from decimal import Decimal, InvalidOperation

import httpx
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field

app = FastAPI(title="TopUpNet Mock", version="1.0.0")
_topups: dict[str, dict[str, str]] = {}


class TopUpRequest(BaseModel):
    payment_reference: str = Field(min_length=1)
    phone_number: str = Field(min_length=7)
    amount: str


class CallbackDecision(BaseModel):
    status: str
    reason: str | None = None


@app.get("/health")
def health():
    return {"status": "ok", "biller": "TopUpNet"}


@app.post("/topups")
def submit_topup(payload: TopUpRequest):
    existing = _topups.get(payload.payment_reference)
    if existing:
        return existing
    try:
        amount = Decimal(payload.amount)
    except InvalidOperation as exc:
        raise HTTPException(status_code=422, detail="Invalid amount") from exc
    if amount <= 0:
        raise HTTPException(status_code=422, detail="Amount must be positive")
    result = {
        "status": "accepted",
        "biller_reference": f"TN-{payload.payment_reference}",
        "message": "Top-up accepted; final result will arrive by callback",
    }
    _topups[payload.payment_reference] = result
    return result


@app.get("/topups/{payment_reference}")
def query_topup(payment_reference: str):
    return _topups.get(
        payment_reference,
        {"status": "unknown", "message": "Top-up reference not found"},
    )


@app.post("/mock/callback/{payment_reference}")
async def decide_callback(
    payment_reference: str,
    decision: CallbackDecision,
    callback_url: str | None = None,
):
    if payment_reference not in _topups:
        raise HTTPException(status_code=404, detail="Top-up not found")
    if decision.status.casefold() not in {"success", "failed"}:
        raise HTTPException(status_code=422, detail="status must be success or failed")
    result = {
        "status": decision.status.casefold(),
        "biller_reference": _topups[payment_reference]["biller_reference"],
        "message": decision.reason or "Mock callback outcome",
    }
    _topups[payment_reference] = result
    callback_payload = {
        "callback_id": f"CB-{payment_reference}",
        "payment_reference": payment_reference,
        "status": result["status"],
        "reason": result["message"],
    }
    if callback_url:
        secret = os.getenv("TOPUPNET_CALLBACK_SECRET", "")
        if not secret:
            raise HTTPException(
                status_code=503, detail="TOPUPNET_CALLBACK_SECRET is not configured"
            )
        raw_body = json.dumps(callback_payload, separators=(",", ":")).encode("utf-8")
        signature = hmac.new(
            secret.encode("utf-8"), raw_body, hashlib.sha256
        ).hexdigest()
        try:
            async with httpx.AsyncClient(timeout=5.0) as client:
                response = await client.post(
                    callback_url,
                    content=raw_body,
                    headers={
                        "Content-Type": "application/json",
                        "X-TopUpNet-Signature": signature,
                    },
                )
                response.raise_for_status()
        except httpx.HTTPError as exc:
            raise HTTPException(
                status_code=502, detail=f"Could not deliver mock callback: {exc}"
            ) from exc
        return {"callback": callback_payload, "paylink_response": response.json()}
    return callback_payload


def reset_mock_state() -> None:
    _topups.clear()
