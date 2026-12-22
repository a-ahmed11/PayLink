"""Observer for reconciliation events delivered by the shared event bus."""

import logging
from collections.abc import Mapping
from typing import Any

from app.events.bus import AsyncEventBus

logger = logging.getLogger(__name__)


class ReconciliationEventObserver:
    """Logs committed report and mismatch events for operational visibility."""

    def __init__(self, bus: AsyncEventBus) -> None:
        self.bus = bus
        self._subscriptions = {
            "reconciliation.report.created": self.handle_report,
            "reconciliation.mismatch.detected": self.handle_mismatch,
        }
        for event_name, handler in self._subscriptions.items():
            self.bus.subscribe(event_name, handler)

    async def handle_report(self, payload: Mapping[str, Any]) -> None:
        logger.info(
            "Reconciliation report event received: report_id=%s biller=%s",
            payload.get("report_id"),
            payload.get("biller_name"),
        )

    async def handle_mismatch(self, payload: Mapping[str, Any]) -> None:
        logger.warning(
            "Reconciliation mismatch event received: report_id=%s count=%s",
            payload.get("report_id"),
            len(payload.get("discrepancies", [])),
        )
