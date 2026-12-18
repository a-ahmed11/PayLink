from datetime import date
from decimal import Decimal

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.database import Base
from app.models.reconciliation import ReconciliationResolutionRecord
from app.reconciliation.schemas import PaymentSnapshot, SettlementEntry
from app.reconciliation.service import ReconciliationService


def test_unknown_payment_resolution_candidates_are_persisted():
    engine = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
    )
    Base.metadata.create_all(bind=engine)
    db = sessionmaker(bind=engine)()
    try:
        report = ReconciliationService().reconcile(
            biller_name="TopUpNet",
            settlement_date=date(2026, 12, 14),
            payments=[PaymentSnapshot("7001", Decimal("30.00"), "Unknown")],
            settlement_entries=[
                SettlementEntry("7001", Decimal("30.00"), "not_received")
            ],
        )
        report_id = ReconciliationService.persist_report(db, report)
        resolution = (
            db.query(ReconciliationResolutionRecord)
            .filter_by(report_id=report_id)
            .one()
        )
        assert resolution.target_status == "Failed"
        assert resolution.requires_wallet_release == 1
        assert resolution.applied == 0
    finally:
        db.close()
        engine.dispose()
