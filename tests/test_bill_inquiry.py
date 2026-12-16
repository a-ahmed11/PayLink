
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient

import app.billers.routes as biller_routes
from app.database import get_db
from app.integrations.base_adapter import BillerOperationNotSupportedError
from app.main import app
from app.models.accounts import LedgerEntry


@pytest.fixture
def inquiry_client(db_session):
    previous_override = app.dependency_overrides.get(get_db)

    def override_get_db():
        yield db_session

    app.dependency_overrides[get_db] = override_get_db

    try:
        with TestClient(app) as client:
            yield client
    finally:
        if previous_override is None:
            app.dependency_overrides.pop(get_db, None)
        else:
            app.dependency_overrides[get_db] = previous_override


class FakeInquiryAdapter:
    def __init__(self, result=None, error=None):
        self.result = result
        self.error = error

    async def inquire(self, request):
        if self.error:
            raise self.error

        return self.result


class FakeBillerFactory:
    def __init__(self, adapter):
        self.adapter = adapter

    def create(self, biller_name):
        return self.adapter


def mock_biller(monkeypatch, result=None, error=None):
    adapter = FakeInquiryAdapter(result=result, error=error)
    factory = FakeBillerFactory(adapter)

    monkeypatch.setattr(
        biller_routes,
        "get_biller_factory",
        lambda: factory,
    )


def prepare_service(sample_service, biller_name, service_type="electricity"):
    sample_service.biller.name = biller_name
    sample_service.biller.is_active = True
    sample_service.is_active = True
    sample_service.service_type = service_type

    return sample_service


def test_electroco_inquiry_returns_amount_fee_and_total(
    inquiry_client, sample_service, monkeypatch
):
    service = prepare_service(sample_service, "ElectroCo")

    mock_biller(
        monkeypatch,
        result={
            "status": "SUCCESS",
            "bill_amount": Decimal("350.00"),
            "biller_reference": "ELECTRO-123",
        },
    )

    response = inquiry_client.post(
        f"/billers/services/{service.service_id}/inquiry",
        json={"customer_fields": {"meter_number": "123456"}},
    )

    assert response.status_code == 200

    data = response.json()

    assert data["status"] == "SUCCESS"
    assert data["bill_amount"] == "350.00"
    assert data["fee"] == "2.50"
    assert data["total_amount"] == "352.50"
    assert data["biller_reference"] == "ELECTRO-123"


def test_aquaco_inquiry_returns_correct_fee(
    inquiry_client, sample_service, monkeypatch
):
    service = prepare_service(
        sample_service,
        "AquaCo",
        service_type="water",
    )

    mock_biller(
        monkeypatch,
        result={
            "status": "SUCCESS",
            "bill_amount": Decimal("200.00"),
            "biller_reference": "AQUA-123",
        },
    )

    response = inquiry_client.post(
        f"/billers/services/{service.service_id}/inquiry",
        json={"customer_fields": {"meter_number": "123456"}},
    )

    assert response.status_code == 200

    data = response.json()

    assert data["bill_amount"] == "200.00"
    assert data["fee"] == "2.50"
    assert data["total_amount"] == "202.50"


def test_failed_inquiry_does_not_charge_wallet(
    inquiry_client, db_session, sample_service, monkeypatch
):
    service = prepare_service(sample_service, "ElectroCo")

    mock_biller(
        monkeypatch,
        result={
            "status": "FAILED",
            "message": "Invalid meter number",
        },
    )

    response = inquiry_client.post(
        f"/billers/services/{service.service_id}/inquiry",
        json={"customer_fields": {"meter_number": "invalid"}},
    )

    assert response.status_code == 422

    # Inquiry must not create any wallet ledger transaction.
    assert db_session.query(LedgerEntry).count() == 0


def test_topupnet_inquiry_returns_501(
    inquiry_client, sample_service, monkeypatch
):
    service = prepare_service(sample_service, "TopUpNet")

    mock_biller(
        monkeypatch,
        error=BillerOperationNotSupportedError(
            "TopUpNet does not support bill inquiry"
        ),
    )

    response = inquiry_client.post(
        f"/billers/services/{service.service_id}/inquiry",
        json={"customer_fields": {"meter_number": "123456"}},
    )

    assert response.status_code == 501


def test_inquiry_rejects_inactive_service(
    inquiry_client, sample_service, monkeypatch
):
    service = prepare_service(sample_service, "ElectroCo")
    service.is_active = False

    mock_biller(
        monkeypatch,
        result={
            "status": "SUCCESS",
            "bill_amount": Decimal("100.00"),
        },
    )

    response = inquiry_client.post(
        f"/billers/services/{service.service_id}/inquiry",
        json={"customer_fields": {"meter_number": "123456"}},
    )

    assert response.status_code == 400


def test_inquiry_rejects_inactive_biller(
    inquiry_client, sample_service, monkeypatch
):
    service = prepare_service(sample_service, "ElectroCo")
    service.biller.is_active = False

    mock_biller(
        monkeypatch,
        result={
            "status": "SUCCESS",
            "bill_amount": Decimal("100.00"),
        },
    )

    response = inquiry_client.post(
        f"/billers/services/{service.service_id}/inquiry",
        json={"customer_fields": {"meter_number": "123456"}},
    )

    assert response.status_code == 400
