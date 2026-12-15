from datetime import date
from decimal import Decimal

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.database import Base
from app.models.reconciliation import (
    ReconciliationDiscrepancyRecord,
    ReconciliationReportRecord,
)
from app.reconciliation.schemas import PaymentSnapshot, SettlementEntry
from app.reconciliation.service import ReconciliationService


def test_reconciliation_report_and_discrepancies_are_persisted():
    engine = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
    )
    Base.metadata.create_all(bind=engine)
    db = sessionmaker(bind=engine)()
    try:
        report = ReconciliationService().reconcile(
            biller_name="ElectroCo",
            settlement_date=date(2026, 12, 14),
            payments=[PaymentSnapshot("1001", Decimal("20.00"), "Failed")],
            settlement_entries=[SettlementEntry("1001", Decimal("20.00"), "success")],
        )
        report_id = ReconciliationService.persist_report(db, report)
        stored = db.get(ReconciliationReportRecord, report_id)
        discrepancies = (
            db.query(ReconciliationDiscrepancyRecord)
            .filter_by(report_id=report_id)
            .all()
        )
        assert stored is not None
        assert stored.mismatch_count == 1
        assert len(discrepancies) == 1
        assert discrepancies[0].discrepancy_type == "STATUS_MISMATCH"
    finally:
        db.close()
        engine.dispose()
