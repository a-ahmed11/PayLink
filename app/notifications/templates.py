"""Small, testable templates for payment outcome notifications."""

from typing import Any, Mapping


def render_payment_message(
    event_type: str, payload: Mapping[str, Any], channel: str
) -> str:
    reference = str(payload.get("payment_reference", "unknown"))
    amount = payload.get("amount")
    reason = str(payload.get("reason") or "No reason provided")
    amount_text = f" Amount: {amount} EGP." if amount is not None else ""

    if event_type == "payment.completed":
        return f"PayLink: payment {reference} completed successfully.{amount_text}"
    if event_type == "payment.failed":
        return f"PayLink: payment {reference} failed. Reason: {reason}.{amount_text}"
    if event_type == "payment.unknown":
        return (
            f"PayLink: payment {reference} is still being processed. "
            "Your funds remain on hold until the biller confirms the result."
        )
    raise ValueError(f"Unsupported payment notification event: {event_type}")
