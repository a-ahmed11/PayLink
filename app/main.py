import asyncio
from contextlib import asynccontextmanager, suppress

from dotenv import load_dotenv
from fastapi import FastAPI
from sqlalchemy import inspect, text

from app import models  # noqa: F401
from app.accounts.routes import router as accounts_router
from app.billers.routes import router as billers_router
from app.config import GLOBAL_MAX_PAYMENT_AMOUNT, GLOBAL_MIN_PAYMENT_AMOUNT
from app.database import Base, engine
from app.fees.routes import router as fees_router
from app.integrations.topupnet_callbacks import router as callbacks_router
from app.notifications import bootstrap as _notification_bootstrap  # noqa: F401
from app.payments import bootstrap as _payment_bootstrap  # noqa: F401
from app.payments.retry_worker import unknown_payment_retry_loop
from app.payments.routes import router as payments_router
from app.reconciliation.routes import router as reconciliation_router
from app.wallet.routes import router as wallet_router

load_dotenv()


@asynccontextmanager
async def lifespan(_app: FastAPI):
    # Create missing tables, including payment_retry_attempts.
    Base.metadata.create_all(bind=engine)

    # Upgrade existing payments table.
    payment_columns = {
        column["name"] for column in inspect(engine).get_columns("payments")
    }

    with engine.begin() as connection:
        if "idempotency_key" not in payment_columns:
            connection.execute(
                text(
                    "ALTER TABLE payments "
                    "ADD COLUMN idempotency_key VARCHAR(100) "
                    "NOT NULL DEFAULT ''"
                )
            )

        if "request_hash" not in payment_columns:
            connection.execute(
                text(
                    "ALTER TABLE payments "
                    "ADD COLUMN request_hash VARCHAR(64) "
                    "NOT NULL DEFAULT ''"
                )
            )

        if "agent_id" not in payment_columns:
            connection.execute(text("ALTER TABLE payments ADD COLUMN agent_id INTEGER"))

        if "updated_at" not in payment_columns:
            connection.execute(
                text("ALTER TABLE payments ADD COLUMN updated_at DATETIME")
            )

        connection.execute(
            text(
                """
                UPDATE payments
                SET idempotency_key = 'LEGACY-' || payment_id
                WHERE idempotency_key = ''
                """
            )
        )

        connection.execute(
            text(
                """
                UPDATE payments
                SET updated_at = created_at
                WHERE updated_at IS NULL
                """
            )
        )

        connection.execute(
            text(
                """
                CREATE UNIQUE INDEX IF NOT EXISTS
                uq_payments_user_idempotency_key
                ON payments (user_id, idempotency_key)
                """
            )
        )

    # Prevent duplicate agent commissions.
    with engine.begin() as connection:
        connection.execute(
            text(
                """
                CREATE UNIQUE INDEX IF NOT EXISTS uq_ledger_commission_reference
                ON ledger_entries (wallet_id, reference)
                WHERE entry_type = 'Commission'
                  AND reference IS NOT NULL
                """
            )
        )

    # Upgrade existing services table.
    service_columns = {
        column["name"] for column in inspect(engine).get_columns("services")
    }

    with engine.begin() as connection:
        if "min_amount" not in service_columns:
            connection.execute(
                text(
                    "ALTER TABLE services ADD COLUMN min_amount NUMERIC(10, 2) "
                    f"NOT NULL DEFAULT {GLOBAL_MIN_PAYMENT_AMOUNT}"
                )
            )

        if "max_amount" not in service_columns:
            connection.execute(
                text(
                    "ALTER TABLE services ADD COLUMN max_amount NUMERIC(10, 2) "
                    f"NOT NULL DEFAULT {GLOBAL_MAX_PAYMENT_AMOUNT}"
                )
            )

    retry_task = asyncio.create_task(unknown_payment_retry_loop())

    try:
        yield
    finally:
        retry_task.cancel()
        with suppress(asyncio.CancelledError):
            await retry_task


app = FastAPI(
    title="PayLink API",
    version="2.0.0",
    lifespan=lifespan,
)


app.include_router(accounts_router, prefix="/accounts")
app.include_router(wallet_router, prefix="/wallets")
app.include_router(billers_router, prefix="/billers")
app.include_router(fees_router, prefix="/fees")
app.include_router(callbacks_router)
app.include_router(reconciliation_router, prefix="/reconciliation")
app.include_router(payments_router, prefix="/payments")


@app.get("/")
def home():
    return {"message": "Welcome to PayLink!", "docs": "/docs"}


@app.get("/health")
def health():
    return {"status": "ok"}
