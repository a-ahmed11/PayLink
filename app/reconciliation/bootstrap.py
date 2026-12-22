"""Register reconciliation event handlers."""

from app.events.bus import event_bus
from app.reconciliation.observer import ReconciliationEventObserver

reconciliation_event_observer = ReconciliationEventObserver(event_bus)
