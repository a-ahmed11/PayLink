"""Import every model here so SQLAlchemy metadata knows all tables."""

from app.models.accounts import LedgerEntry, TopUp, User, Wallet
from app.models.catalog import Biller, BillerService, RequiredField
from app.models.integration import BillerCallbackRecord
from app.models.notifications import NotificationRecord
from app.models.payment import Payment
from app.models.payment_history import PaymentStatusHistory
from app.models.reconciliation import (
    ReconciliationDiscrepancyRecord,
    ReconciliationReportRecord,
    ReconciliationResolutionRecord,
)

__all__ = [
    "Biller",
    "BillerCallbackRecord",
    "BillerService",
    "LedgerEntry",
    "NotificationRecord",
    "Payment",
    "PaymentStatusHistory",
    "ReconciliationDiscrepancyRecord",
    "ReconciliationReportRecord",
    "ReconciliationResolutionRecord",
    "RequiredField",
    "TopUp",
    "User",
    "Wallet",
]
