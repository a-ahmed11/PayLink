import asyncio

import httpx
import pytest

from app.integrations.base_adapter import BillerValidationError
from app.integrations.electroco_v2_adapter import ElectroCoV2Adapter
from app.mocks import electroco


def test_electroco_v2_signs_requests_and_converts_piasters():
    async def run():
        electroco.reset_mock_state()
        transport = httpx.ASGITransport(app=electroco.app)
        async with httpx.AsyncClient(
            transport=transport, base_url="http://electroco"
        ) as client:
            adapter = ElectroCoV2Adapter(
                "http://electroco",
                signing_secret="test-secret",
                client=client,
            )
            # The mock server uses the shared test secret from its environment.
            import os

            previous = os.environ.get("ELECTROCO_V2_SIGNING_SECRET")
            os.environ["ELECTROCO_V2_SIGNING_SECRET"] = "test-secret"
            try:
                inquiry = await adapter.inquire({"meter_number": "MTR-2"})
                payment = await adapter.pay(
                    {
                        "payment_reference": "2002",
                        "meter_number": "MTR-2",
                        "amount": "350.00",
                    }
                )
            finally:
                if previous is None:
                    os.environ.pop("ELECTROCO_V2_SIGNING_SECRET", None)
                else:
                    os.environ["ELECTROCO_V2_SIGNING_SECRET"] = previous
        assert str(inquiry["bill_amount"]) == "350.00"
        assert payment["status"] == "SUCCESS"
        assert str(payment["amount"]) == "350.00"
        assert payment["error_code"] is None
        assert payment["message"] == "Signed v2 payment accepted"

    asyncio.run(run())


def test_electroco_v2_rejects_fractional_piaster_amount():
    try:
        ElectroCoV2Adapter._to_piasters("1.001")
    except ValueError as exc:
        assert "2 decimals" in str(exc)
    else:
        raise AssertionError("Expected amount validation to fail")


def test_electroco_v2_status_is_trimmed_and_paid_is_success():
    assert ElectroCoV2Adapter._status(" paid ") == "SUCCESS"


def test_electroco_v2_mock_failure_returns_v1_compatible_error_fields(monkeypatch):
    async def run():
        electroco.reset_mock_state()
        monkeypatch.setenv("ELECTROCO_V2_MOCK_FAIL", "1")
        monkeypatch.setenv("ELECTROCO_V2_SIGNING_SECRET", "test-secret")
        transport = httpx.ASGITransport(app=electroco.app)
        async with httpx.AsyncClient(
            transport=transport, base_url="http://electroco"
        ) as client:
            adapter = ElectroCoV2Adapter(
                "http://electroco", signing_secret="test-secret", client=client
            )
            result = await adapter.pay(
                {
                    "payment_reference": "V2-FAIL-1",
                    "meter_number": "MTR-FAIL",
                    "amount": "25.00",
                }
            )
        assert result["status"] == "FAILED"
        assert result["amount"].as_tuple().exponent == -2
        assert result["error_code"] == "BILLER_DECLINED"
        assert "rejected" in result["message"].casefold()

    asyncio.run(run())


def test_electroco_v2_mock_delay_can_be_configured(monkeypatch):
    async def run():
        electroco.reset_mock_state()
        monkeypatch.setenv("ELECTROCO_V2_MOCK_DELAY_MS", "20")
        monkeypatch.setenv("ELECTROCO_V2_SIGNING_SECRET", "test-secret")
        transport = httpx.ASGITransport(app=electroco.app)
        async with httpx.AsyncClient(
            transport=transport, base_url="http://electroco"
        ) as client:
            adapter = ElectroCoV2Adapter(
                "http://electroco", signing_secret="test-secret", client=client
            )
            started = asyncio.get_running_loop().time()
            await adapter.inquire({"meter_number": "MTR-DELAY"})
            inquiry_elapsed = asyncio.get_running_loop().time() - started
            await adapter.pay(
                {
                    "payment_reference": "V2-DELAY",
                    "meter_number": "MTR-DELAY",
                    "amount": "1.00",
                }
            )
            started = asyncio.get_running_loop().time()
            await adapter.query_status("V2-DELAY")
            status_elapsed = asyncio.get_running_loop().time() - started
        assert inquiry_elapsed >= 0.02
        assert status_elapsed >= 0.02

    asyncio.run(run())


def test_electroco_v2_invalid_request_uses_shared_validation_error():
    adapter = ElectroCoV2Adapter("http://electroco", signing_secret="test-secret")
    with pytest.raises(BillerValidationError):
        asyncio.run(
            adapter.pay({"payment_reference": "", "meter_number": "M1", "amount": 1})
        )
