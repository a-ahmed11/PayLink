"""Notification delivery, persistence, and retry policy."""

import hashlib
from collections.abc import Mapping
from datetime import datetime, timezone
from typing import Any

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models.notifications import NotificationRecord
from app.notifications.providers import DeliveryResult, NotificationProvider
from app.notifications.templates import render_payment_message

RETRYABLE_CHANNELS = {"sms", "email"}
SUPPORTED_CHANNELS = {"sms", "push", "email"}
PAYMENT_OUTCOME_EVENTS = {
    "payment.completed",
    "payment.failed",
    "payment.unknown",
}


class NotificationService:
    """Create, send, and retry notifications without changing payment outcomes."""

    def __init__(
        self,
        db: Session,
        providers: Mapping[str, NotificationProvider],
        *,
        max_retries: int = 3,
    ) -> None:
        if max_retries < 0:
            raise ValueError("max_retries cannot be negative")
        self.db = db
        self.providers = {
            name.casefold(): provider for name, provider in providers.items()
        }
        self.max_retries = max_retries

    def _create_record(
        self,
        *,
        payment_reference: str,
        recipient: str,
        channel: str,
        message: str,
        event_key: str,
    ) -> tuple[NotificationRecord, bool]:
        normalized_channel = channel.casefold()
        if normalized_channel not in SUPPORTED_CHANNELS:
            raise ValueError(f"Unsupported notification channel: {channel}")

        existing = (
            self.db.query(NotificationRecord)
            .filter(
                NotificationRecord.event_key == event_key,
                NotificationRecord.channel == normalized_channel,
            )
            .first()
        )
        if existing is not None:
            return existing, False

        record = NotificationRecord(
            payment_reference=payment_reference,
            event_key=event_key,
            recipient=recipient,
            channel=normalized_channel,
            message=message,
            status="Pending",
            retry_count=0,
            max_retries=self.max_retries,
        )
        self.db.add(record)
        try:
            self.db.commit()
            self.db.refresh(record)
            return record, True
        except IntegrityError:
            # The unique key closes the race between concurrent event consumers.
            self.db.rollback()
            existing = (
                self.db.query(NotificationRecord)
                .filter(
                    NotificationRecord.event_key == event_key,
                    NotificationRecord.channel == normalized_channel,
                )
                .first()
            )
            if existing is None:
                raise
            return existing, False

    async def _deliver(self, record: NotificationRecord) -> bool:
        provider = self.providers.get(record.channel)
        if provider is None:
            record.status = "Failed"
            record.last_error = f"No provider configured for channel '{record.channel}'"
            self.db.commit()
            return False
        try:
            result = await provider.send(record.recipient, record.message)
        except Exception as exc:  # Provider failure must not reverse a payment.
            result = DeliveryResult(delivered=False, error=str(exc))
        if result.delivered:
            record.status = "Delivered"
            record.last_error = None
            record.sent_at = datetime.now(timezone.utc)
            self.db.commit()
            return True
        record.status = "Failed"
        record.last_error = result.error or "Provider did not confirm delivery"
        if record.channel in RETRYABLE_CHANNELS and record.max_retries == 0:
            record.status = "Undelivered"
        self.db.commit()
        return False

    @staticmethod
    def _event_key(
        event_type: str, payment_reference: str, payload: Mapping[str, Any]
    ) -> str:
        """Return a stable storage key for one source event."""
        source_event_id = str(payload.get("event_id") or "").strip()
        if not source_event_id:
            source_event_id = f"{event_type}:{payment_reference}"
        return hashlib.sha256(source_event_id.encode("utf-8")).hexdigest()

    async def notify_payment_outcome(
        self,
        event_type: str,
        payload: Mapping[str, Any],
    ) -> list[NotificationRecord]:
        if event_type not in PAYMENT_OUTCOME_EVENTS:
            raise ValueError(f"Unsupported payment event: {event_type}")
        payment_reference = str(payload.get("payment_reference", "")).strip()
        if not payment_reference:
            raise ValueError("payment_reference is required")

        recipients = {
            "sms": payload.get("phone_number"),
            "push": payload.get("push_token"),
            "email": payload.get("email"),
        }
        channels = ["sms", "push"]
        if recipients["email"]:
            channels.append("email")

        event_key = self._event_key(event_type, payment_reference, payload)

        records: list[NotificationRecord] = []
        for channel in channels:
            recipient = recipients[channel]
            if not recipient:
                continue
            record, created = self._create_record(
                payment_reference=payment_reference,
                recipient=str(recipient),
                channel=channel,
                message=render_payment_message(event_type, payload, channel),
                event_key=event_key,
            )
            if created:
                await self._deliver(record)
            records.append(record)
        return records

    async def retry_notification(self, notification_id: int) -> bool:
        record = self.db.get(NotificationRecord, notification_id)
        if record is None:
            raise ValueError(f"Notification {notification_id} was not found")
        if record.status != "Failed":
            return record.status == "Delivered"
        if record.channel not in RETRYABLE_CHANNELS:
            return False
        if record.retry_count >= record.max_retries:
            record.status = "Undelivered"
            self.db.commit()
            return False

        record.retry_count += 1
        succeeded = await self._deliver(record)
        if not succeeded and record.retry_count >= record.max_retries:
            record.status = "Undelivered"
            self.db.commit()
        return succeeded

    async def retry_failed_once(self) -> dict[str, int]:
        """Run one scheduled retry for each currently failed SMS/email record."""
        records = (
            self.db.query(NotificationRecord)
            .filter(
                NotificationRecord.status == "Failed",
                NotificationRecord.channel.in_(sorted(RETRYABLE_CHANNELS)),
            )
            .order_by(NotificationRecord.created_at, NotificationRecord.notification_id)
            .all()
        )
        result = {"attempted": 0, "delivered": 0, "undelivered": 0}
        # Import locally to keep the Command -> Service dependency one-way at
        # module import time while ensuring the worker uses the real command.
        from app.notifications.commands import RetryNotificationCommand

        for record in records:
            result["attempted"] += 1
            command = RetryNotificationCommand(self, record.notification_id)
            if await command.execute():
                result["delivered"] += 1
            elif record.status == "Undelivered":
                result["undelivered"] += 1
        return result
