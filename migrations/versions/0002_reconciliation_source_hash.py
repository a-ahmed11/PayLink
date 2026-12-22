"""Make settlement report uploads idempotent by source-file hash.

Revision ID: 0002_reconciliation_source_hash
Revises: 0001_initial_schema
"""

import sqlalchemy as sa
from alembic import op

revision = "0002_reconciliation_source_hash"
down_revision = "0001_initial_schema"
branch_labels = None
depends_on = None


def upgrade():
    connection = op.get_bind()
    inspector = sa.inspect(connection)
    columns = {item["name"] for item in inspector.get_columns("reconciliation_reports")}
    if "source_hash" not in columns:
        op.add_column(
            "reconciliation_reports",
            sa.Column("source_hash", sa.String(length=64), nullable=True),
        )

    index_names = {item["name"] for item in sa.inspect(connection).get_indexes("reconciliation_reports")}
    if "uq_reconciliation_report_source" not in index_names:
        op.create_index(
            "uq_reconciliation_report_source",
            "reconciliation_reports",
            ["biller_name", "settlement_date", "source_hash"],
            unique=True,
        )


def downgrade():
    op.drop_index(
        "uq_reconciliation_report_source",
        table_name="reconciliation_reports",
    )
    op.drop_column("reconciliation_reports", "source_hash")
