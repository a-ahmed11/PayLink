"""Local notification observer wiring using mock delivery providers.

Replace these mocks with team-approved SMS/push/email provider implementations
for deployment. No real messages leave this application.
"""

from app.database import SessionLocal
from app.events.bus import event_bus
from app.notifications.observer import NotificationObserver
from app.notifications.providers import (
    MockEmailProvider,
    MockPushProvider,
    MockSMSProvider,
)

mock_notification_providers = {
    "sms": MockSMSProvider(),
    "push": MockPushProvider(),
    "email": MockEmailProvider(),
}
notification_observer = NotificationObserver(
    event_bus,
    SessionLocal,
    mock_notification_providers,
)
