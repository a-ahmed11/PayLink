from fastapi import FastAPI
from app.database import Base, engine
# Importing the models registers every table with SQLAlchemy metadata.
from app import models  # noqa: F401
from app.accounts.routes import router as accounts_router
from app.wallet.routes import router as wallet_router
from app.billers.routes import router as billers_router
from app.fees.routes import router as fees_router

app = FastAPI(title="PayLink API", version="2.0.0")

@app.on_event("startup")
def create_tables_for_local_development():
    # Convenient for this student SQLite setup. For production, use Alembic migrations.
    Base.metadata.create_all(bind=engine)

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
