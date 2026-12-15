"""Tests for the local TopUpNet mock server and callback delivery helper."""

import hashlib
import hmac
import json

from fastapi.testclient import TestClient

from app.mocks import topupnet


def setup_function():
    topupnet.reset_mock_state()


def teardown_function():
    topupnet.reset_mock_state()


def test_topupnet_mock_accepts_topup_and_returns_same_reference_on_duplicate():
    client = TestClient(topupnet.app)
    payload = {
        "payment_reference": "PAY-101",
        "phone_number": "01012345678",
        "amount": "50.00",
    }

    first = client.post("/topups", json=payload)
    second = client.post("/topups", json=payload)

    assert first.status_code == 200
    assert first.json()["status"] == "accepted"
    assert second.json() == first.json()


def test_topupnet_mock_callback_updates_queryable_status():
    client = TestClient(topupnet.app)
    client.post(
        "/topups",
        json={
            "payment_reference": "PAY-102",
            "phone_number": "01012345678",
            "amount": "25.00",
        },
    )

    response = client.post(
        "/mock/callback/PAY-102",
        json={"status": "success", "reason": "Mock success"},
    )

    assert response.status_code == 200
    assert response.json()["status"] == "success"
    assert client.get("/topups/PAY-102").json()["status"] == "success"


def test_topupnet_mock_delivers_signed_callback(monkeypatch):
    secret = "test-topupnet-secret"
    monkeypatch.setenv("TOPUPNET_CALLBACK_SECRET", secret)
    client = TestClient(topupnet.app)
    client.post(
        "/topups",
        json={
            "payment_reference": "PAY-103",
            "phone_number": "01012345678",
            "amount": "30.00",
        },
    )
    captured = {}

    class FakeResponse:
        def raise_for_status(self):
            return None

        @staticmethod
        def json():
            return {"accepted": True, "duplicate": False}

    class FakeAsyncClient:
        def __init__(self, timeout):
            captured["timeout"] = timeout

        async def __aenter__(self):
            return self

        async def __aexit__(self, exc_type, exc, tb):
            return False

        async def post(self, url, *, content, headers):
            captured.update(url=url, content=content, headers=headers)
            return FakeResponse()

    monkeypatch.setattr(topupnet.httpx, "AsyncClient", FakeAsyncClient)

    response = client.post(
        "/mock/callback/PAY-103?callback_url=http://127.0.0.1:8000/integrations/callbacks/topupnet",
        json={"status": "success"},
    )

    expected_signature = hmac.new(
        secret.encode("utf-8"), captured["content"], hashlib.sha256
    ).hexdigest()
    callback_payload = json.loads(captured["content"])

    assert response.status_code == 200
    assert captured["timeout"] == 5.0
    assert captured["url"].endswith("/integrations/callbacks/topupnet")
    assert captured["headers"]["X-TopUpNet-Signature"] == expected_signature
    assert callback_payload["payment_reference"] == "PAY-103"
