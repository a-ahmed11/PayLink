"""Authenticated, idempotent TopUpNet callback ingestion."""

import hashlib
import hmac
import json
import os
from datetime import datetime, timezone
from typing import Literal

from fastapi import APIRouter, Depends, Header, HTTPException, Request
from pydantic import BaseModel, Field, ValidationError
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.database import get_db
from app.events.bus import event_bus
from app.models.integration import BillerCallbackRecord
from app.models.payment import Payment

router = APIRouter(tags=["Biller Callbacks"])
FINAL_PAYMENT_STATES = {"Completed", "Failed", "Rejected", "Refunded"}


class TopUpNetCallback(BaseModel):
    callback_id: str = Field(min_length=1, max_length=120)
    payment_reference: str = Field(min_length=1, max_length=120)
    status: Literal["success", "failed"]
    reason: str | None = Field(default=None, max_length=500)


def sign_callback(raw_body: bytes, secret: str) -> str:
    """Return the provisional mock-contract HMAC-SHA256 callback signature."""
    return hmac.new(secret.encode("utf-8"), raw_body, hashlib.sha256).hexdigest()


def verify_callback_signature(raw_body: bytes, signature: str, secret: str) -> bool:
    if not secret or not signature:
        return False
    expected = sign_callback(raw_body, secret)
    supplied = signature.removeprefix("sha256=")
    return hmac.compare_digest(expected, supplied)


def _callback_event_payload(callback: TopUpNetCallback) -> dict[str, object]:
    """Build a broker-safe event envelope with a deterministic callback ID."""
    return {
        "event_type": "topupnet.callback.received",
        "event_id": f"topupnet:{callback.callback_id}",
        "occurred_at": datetime.now(timezone.utc).isoformat(),
        "callback_id": callback.callback_id,
        "payment_reference": callback.payment_reference,
        "outcome": callback.status.upper(),
        "reason": callback.reason,
    }


def process_callback(
    db: Session,
    callback: TopUpNetCallback,
) -> dict[str, object]:
    """Persist a callback once; duplicates and late final-state callbacks are logged.

    Payment-state changes are intentionally delegated to the Payment Processing
    owner through the published event, rather than modifying their state machine
    or wallet ledger from the integration module.
    """
    existing = (
        db.query(BillerCallbackRecord)
        .filter(
            BillerCallbackRecord.biller_name == "TopUpNet",
            BillerCallbackRecord.callback_id == callback.callback_id,
        )
        .first()
    )
    if existing:
        existing.duplicate_count += 1
        existing.last_duplicate_at = datetime.now(timezone.utc)
        db.commit()
        return {
            "accepted": True,
            "duplicate": True,
            "ignored": True,
            "callback_id": callback.callback_id,
            "duplicate_count": existing.duplicate_count,
        }

    payload = callback.model_dump()
    payment = None
    if callback.payment_reference.isdigit():
        payment = db.get(Payment, int(callback.payment_reference))
    ignored_reason = None
    if payment is None:
        ignored_reason = "payment_not_found_or_reference_not_numeric"
    elif payment.status in FINAL_PAYMENT_STATES:
        ignored_reason = "payment_already_final"

    record = BillerCallbackRecord(
        biller_name="TopUpNet",
        callback_id=callback.callback_id,
        payment_reference=callback.payment_reference,
        outcome=callback.status.upper(),
        payload_json=json.dumps(payload, sort_keys=True),
        ignored_reason=ignored_reason,
    )
    db.add(record)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        # A concurrent duplicate won the unique-constraint race. Re-read it and
        # record that this delivery was received again.
        existing = (
            db.query(BillerCallbackRecord)
            .filter(
                BillerCallbackRecord.biller_name == "TopUpNet",
                BillerCallbackRecord.callback_id == callback.callback_id,
            )
            .first()
        )
        if existing:
            existing.duplicate_count += 1
            existing.last_duplicate_at = datetime.now(timezone.utc)
            db.commit()
        return {
            "accepted": True,
            "duplicate": True,
            "ignored": True,
            "callback_id": callback.callback_id,
        }

    return {
        "accepted": True,
        "duplicate": False,
        "ignored": ignored_reason is not None,
        "ignored_reason": ignored_reason,
        "callback_id": callback.callback_id,
    }


@router.post("/integrations/callbacks/topupnet")
async def receive_topupnet_callback(
    request: Request,
    x_topupnet_signature: str | None = Header(default=None),
    db: Session = Depends(get_db),
):
    raw_body = await request.body()
    secret = os.getenv("TOPUPNET_CALLBACK_SECRET", "")
    if not secret:
        raise HTTPException(
            status_code=503, detail="TopUpNet callback secret is not configured"
        )
    if not verify_callback_signature(raw_body, x_topupnet_signature or "", secret):
        raise HTTPException(
            status_code=401, detail="Invalid TopUpNet callback signature"
        )
    try:
        callback = TopUpNetCallback.model_validate_json(raw_body)
    except ValidationError as exc:
        raise HTTPException(status_code=422, detail=exc.errors()) from exc

    result = process_callback(db, callback)
    if not result["duplicate"] and not result["ignored"]:
        await event_bus.publish(
            "topupnet.callback.received",
            _callback_event_payload(callback),
        )
    return result
