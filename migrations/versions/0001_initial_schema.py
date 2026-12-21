"""Baseline PayLink schema and compatibility updates for existing SQLite DBs.

Revision ID: 0001_initial_schema
Revises:
"""
from alembic import op
from sqlalchemy import inspect, text

from app import models  # noqa: F401
from app.database import Base

revision = "0001_initial_schema"
down_revision = None
branch_labels = None
depends_on = None


def _columns(connection, table_name):
    inspector = inspect(connection)
    if table_name not in inspector.get_table_names():
        return set()
    return {column["name"] for column in inspector.get_columns(table_name)}


def upgrade():
    connection = op.get_bind()

    # Create tables missing from a fresh database. Existing tables are preserved.
    Base.metadata.create_all(bind=connection)

    # Bring forward older project databases that were upgraded manually in main.py.
    payment_columns = _columns(connection, "payments")
    if "idempotency_key" not in payment_columns:
        connection.execute(text(
            "ALTER TABLE payments ADD COLUMN idempotency_key VARCHAR(100) NOT NULL DEFAULT ''"
        ))
    if "request_hash" not in payment_columns:
        connection.execute(text(
            "ALTER TABLE payments ADD COLUMN request_hash VARCHAR(64) NOT NULL DEFAULT ''"
        ))
    if "agent_id" not in payment_columns:
        connection.execute(text("ALTER TABLE payments ADD COLUMN agent_id INTEGER"))
    if "updated_at" not in payment_columns:
        connection.execute(text("ALTER TABLE payments ADD COLUMN updated_at DATETIME"))

    connection.execute(text("""
        UPDATE payments
        SET idempotency_key = 'LEGACY-' || payment_id
        WHERE idempotency_key = ''
    """))
    connection.execute(text("""
        UPDATE payments SET updated_at = created_at WHERE updated_at IS NULL
    """))
    connection.execute(text("""
        CREATE UNIQUE INDEX IF NOT EXISTS uq_payments_user_idempotency_key
        ON payments (user_id, idempotency_key)
    """))

    service_columns = _columns(connection, "services")
    if "min_amount" not in service_columns:
        connection.execute(text(
            "ALTER TABLE services ADD COLUMN min_amount NUMERIC(10, 2) NOT NULL DEFAULT 5.00"
        ))
    if "max_amount" not in service_columns:
        connection.execute(text(
            "ALTER TABLE services ADD COLUMN max_amount NUMERIC(10, 2) NOT NULL DEFAULT 10000.00"
        ))

    connection.execute(text("""
        CREATE UNIQUE INDEX IF NOT EXISTS uq_ledger_commission_reference
        ON ledger_entries (wallet_id, reference)
        WHERE entry_type = 'Commission' AND reference IS NOT NULL
    """))


def downgrade():
    # This is the baseline for existing student data. Automatically dropping
    # financial tables would destroy wallet/payment history, so downgrade is
    # intentionally non-destructive. Future revisions should have real downgrades.
    pass
