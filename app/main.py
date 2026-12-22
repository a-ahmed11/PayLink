
import asyncio
from contextlib import asynccontextmanager, suppress

from alembic import command
from alembic.config import Config
from fastapi import FastAPI
from sqlalchemy import text

from app import models  # noqa: F401
from app.accounts.routes import router as accounts_router
from app.billers.routes import router as billers_router
from app.database import engine
from app.events.bus import event_bus
from app.fees.routes import router as fees_router
from app.integrations.topupnet_callbacks import router as callbacks_router
from app.notifications import bootstrap as _notification_bootstrap  # noqa: F401
from app.notifications.retry_worker import notification_retry_loop
from app.payments import bootstrap as _payment_bootstrap  # noqa: F401
from app.payments.retry_worker import unknown_payment_retry_loop
from app.payments.routes import router as payments_router
from app.reconciliation import bootstrap as _reconciliation_bootstrap  # noqa: F401
from app.reconciliation.routes import router as reconciliation_router
from app.wallet.routes import router as wallet_router


def run_database_migrations() -> None:
    """Apply checked-in Alembic migrations before serving API requests."""
    config = Config("alembic.ini")
    command.upgrade(config, "head")


@asynccontextmanager
async def lifespan(_app: FastAPI):
    run_database_migrations()
    await event_bus.start()
    payment_retry_task = asyncio.create_task(unknown_payment_retry_loop())
    notification_retry_task = asyncio.create_task(notification_retry_loop())

    try:
        yield
    finally:
        for task in (payment_retry_task, notification_retry_task):
            task.cancel()
        for task in (payment_retry_task, notification_retry_task):
            with suppress(asyncio.CancelledError):
                await task
        await event_bus.close()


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
    # A lightweight readiness check: API process and database must respond.
    with engine.connect() as connection:
        connection.execute(text("SELECT 1"))
    return {"status": "ok", "database": "ok"}
