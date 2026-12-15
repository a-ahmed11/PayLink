from contextlib import asynccontextmanager

from fastapi import FastAPI
from sqlalchemy import inspect, text

from app import models  # noqa: F401
from app.accounts.routes import router as accounts_router
from app.config import GLOBAL_MAX_PAYMENT_AMOUNT, GLOBAL_MIN_PAYMENT_AMOUNT
from app.billers.routes import router as billers_router
from app.database import Base, engine
from app.fees.routes import router as fees_router
from app.wallet.routes import router as wallet_router


@asynccontextmanager
async def lifespan(_app: FastAPI):
    # Convenient for this student SQLite setup. For production, use Alembic migrations.
    Base.metadata.create_all(bind=engine)
    # create_all does not add columns to an existing SQLite table. Upgrade older
    # local databases safely and give existing services the global defaults.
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
    yield


app = FastAPI(title="PayLink API", version="2.0.0", lifespan=lifespan)


app.include_router(accounts_router, prefix="/accounts")
app.include_router(wallet_router, prefix="/wallets")
app.include_router(billers_router, prefix="/billers")
app.include_router(fees_router, prefix="/fees")


@app.get("/")
def home():
    return {"message": "Welcome to PayLink!", "docs": "/docs"}


@app.get("/health")
def health():
    return {"status": "ok"}
