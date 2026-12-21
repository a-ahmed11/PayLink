"""Persistence models for settlement reconciliation reports and discrepancies."""

from datetime import datetime, timezone

from sqlalchemy import (
    Boolean,
    Column,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    Text,
)

from app.database import Base


class ReconciliationReportRecord(Base):
    __tablename__ = "reconciliation_reports"
    __table_args__ = (
        Index(
            "uq_reconciliation_report_source",
            "biller_name",
            "settlement_date",
            "source_hash",
            unique=True,
        ),
    )

    report_id = Column(Integer, primary_key=True, index=True)
    biller_name = Column(String(80), nullable=False, index=True)
    settlement_date = Column(Date, nullable=False)
    source_hash = Column(String(64), nullable=True)
    total_entries = Column(Integer, nullable=False, default=0)
    matched_count = Column(Integer, nullable=False, default=0)
    mismatch_count = Column(Integer, nullable=False, default=0)
    unmatched_count = Column(Integer, nullable=False, default=0)
    created_at = Column(
        DateTime, nullable=False, default=lambda: datetime.now(timezone.utc)
    )


class ReconciliationDiscrepancyRecord(Base):
    __tablename__ = "reconciliation_discrepancies"

    discrepancy_id = Column(Integer, primary_key=True, index=True)
    report_id = Column(
        Integer,
        ForeignKey("reconciliation_reports.report_id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    payment_reference = Column(String(120), nullable=True, index=True)
    discrepancy_type = Column(String(60), nullable=False)
    paylink_status = Column(String(30), nullable=True)
    biller_status = Column(String(30), nullable=True)
    paylink_amount = Column(Numeric(12, 2), nullable=True)
    biller_amount = Column(Numeric(12, 2), nullable=True)
    note = Column(Text, nullable=False)
    reviewed = Column(Boolean, nullable=False, default=False)


class ReconciliationResolutionRecord(Base):
    __tablename__ = "reconciliation_resolutions"

    resolution_id = Column(Integer, primary_key=True, index=True)
    report_id = Column(
        Integer,
        ForeignKey("reconciliation_reports.report_id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    payment_reference = Column(String(120), nullable=False, index=True)
    target_status = Column(String(30), nullable=False)
    reason = Column(Text, nullable=False)
    requires_wallet_release = Column(Boolean, nullable=False, default=False)
    applied = Column(Boolean, nullable=False, default=False)
