import asyncio

import httpx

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

    asyncio.run(run())


def test_electroco_v2_rejects_fractional_piaster_amount():
    try:
        ElectroCoV2Adapter._to_piasters("1.001")
    except ValueError as exc:
        assert "2 decimals" in str(exc)
    else:
        raise AssertionError("Expected amount validation to fail")
