"""Local notification observer wiring using mock delivery providers.

Replace these mocks with team-approved SMS/push/email provider implementations
for deployment. No real messages leave this application.
"""

import os

from app.database import SessionLocal
from app.events.bus import event_bus
from app.notifications.observer import NotificationObserver
from app.notifications.providers import (
    MockEmailProvider,
    MockPushProvider,
    MockSMSProvider,
)

MOCK_SMS_FAIL = os.getenv("MOCK_SMS_FAIL", "0").strip() == "1"

mock_notification_providers = {
    "sms": MockSMSProvider(force_failure=MOCK_SMS_FAIL),
    "push": MockPushProvider(),
    "email": MockEmailProvider(),
}
notification_observer = NotificationObserver(
    event_bus,
    SessionLocal,
    mock_notification_providers,
)
