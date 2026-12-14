from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app import models  # noqa: F401
from app.database import Base, get_db
from app.main import app

TEST_ENGINE = create_engine(
    "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
)
TestingSession = sessionmaker(autocommit=False, autoflush=False, bind=TEST_ENGINE)


def override_get_db():
    db = TestingSession()
    try:
        yield db
    finally:
        db.close()


app.dependency_overrides[get_db] = override_get_db


def setup_function():
    Base.metadata.drop_all(bind=TEST_ENGINE)
    Base.metadata.create_all(bind=TEST_ENGINE)


def test_register_creates_basic_customer_and_wallet():
    with TestClient(app) as client:
        response = client.post(
            "/accounts/register",
            json={
                "name": "Moataz",
                "email": "moataz@example.com",
                "phone": "01000000000",
            },
        )
        assert response.status_code == 201
        assert response.json()["verification_level"] == "Basic"
        wallet = client.get(f"/wallets/{response.json()['user_id']}")
        assert wallet.status_code == 200
        assert wallet.json()["available_balance"] == "0.00"


def test_duplicate_email_is_rejected():
    with TestClient(app) as client:
        payload = {
            "name": "Moataz",
            "email": "same@example.com",
            "phone": "01000000001",
        }
        assert client.post("/accounts/register", json=payload).status_code == 201
        payload["phone"] = "01000000002"
        assert client.post("/accounts/register", json=payload).status_code == 409


def test_topup_is_recorded_in_ledger_and_balance_is_derived():
    with TestClient(app) as client:
        user = client.post(
            "/accounts/register",
            json={
                "name": "Test User",
                "email": "test@example.com",
                "phone": "01000000003",
            },
        ).json()
        topup = client.post(
            f"/wallets/{user['user_id']}/topups",
            json={"amount": "125.50", "method": "SimulatedCard"},
        )
        assert topup.status_code == 201
        wallet = client.get(f"/wallets/{user['user_id']}").json()
        assert wallet["available_balance"] == "125.50"
        assert len(wallet["history"]) == 1


def test_biller_service_and_required_fields():
    with TestClient(app) as client:
        biller = client.post("/billers", json={"name": "ElectroCo"})
        assert biller.status_code == 201
        biller_id = biller.json()["biller_id"]
        service = client.post(
            f"/billers/{biller_id}/services",
            json={
                "name": "Electricity Bill",
                "service_type": "electricity",
                "required_fields": [{"name": "meter_number", "label": "Meter Number"}],
            },
        )
        assert service.status_code == 201
        listing = client.get("/billers").json()
        assert listing[0]["services"][0]["required_fields"][0]["name"] == "meter_number"


def test_failed_topup_does_not_change_wallet_balance():
    with TestClient(app) as client:
        user = client.post(
            "/accounts/register",
            json={
                "name": "Failure User",
                "email": "failure@example.com",
                "phone": "01000000004",
            },
        ).json()
        topup = client.post(
            f"/wallets/{user['user_id']}/topups",
            json={"amount": "90.00", "method": "AgentCash", "simulate_success": False},
        )
        assert topup.status_code == 201
        assert topup.json()["status"] == "Failed"
        wallet = client.get(f"/wallets/{user['user_id']}").json()
        assert wallet["available_balance"] == "0.00"
        assert wallet["history"] == []
