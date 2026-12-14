"""Command Pattern for retrying one notification delivery."""

from dataclasses import dataclass

from app.notifications.service import NotificationService


@dataclass
class RetryNotificationCommand:
    """Encapsulate a single notification retry operation."""

    service: NotificationService
    notification_id: int

    async def execute(self) -> bool:
        return await self.service.retry_notification(self.notification_id)
