"""Adapter tests use in-process HTTP transports; no external services are needed."""

import asyncio

import httpx
import pytest

from app.integrations.aquaco_adapter import AquaCoAdapter
from app.integrations.base_adapter import (
    BillerOperationNotSupportedError,
    BillerProtocolError,
    BillerTimeoutError,
    BillerValidationError,
)
from app.integrations.electroco_adapter import ElectroCoAdapter
from app.integrations.topupnet_adapter import TopUpNetAdapter
from app.mocks import aquaco, electroco, topupnet


def test_electroco_adapter_inquiry_and_payment_against_mock():
    async def run():
        electroco.reset_mock_state()
        transport = httpx.ASGITransport(app=electroco.app)
        async with httpx.AsyncClient(
            transport=transport, base_url="http://electroco"
        ) as client:
            adapter = ElectroCoAdapter("http://electroco", client=client)
            inquiry = await adapter.inquire({"meter_number": "MTR-1"})
            payment = await adapter.pay(
                {
                    "payment_reference": "1001",
                    "meter_number": "MTR-1",
                    "amount": "350.00",
                }
            )
            status = await adapter.query_status("1001")
        assert inquiry["bill_amount"] == pytest.approx(350)
        assert inquiry["status"] == "SUCCESS"
        assert payment["status"] == "SUCCESS"
        assert status["status"] == "SUCCESS"

    asyncio.run(run())


def test_electroco_timeout_is_not_treated_as_failure():
    def timeout_handler(request):
        raise httpx.ReadTimeout("simulated timeout", request=request)

    async def run():
        transport = httpx.MockTransport(timeout_handler)
        async with httpx.AsyncClient(transport=transport) as client:
            adapter = ElectroCoAdapter("https://electroco.test", client=client)
            with pytest.raises(BillerTimeoutError):
                await adapter.inquire({"meter_number": "MTR-1"})

    asyncio.run(run())


def test_aquaco_adapter_xml_inquiry_payment_and_overpayment_mapping(monkeypatch):
    monkeypatch.setenv("AQUACO_MOCK_DELAY_SECONDS", "0")

    async def run():
        aquaco.reset_mock_state()
        transport = httpx.ASGITransport(app=aquaco.app)
        async with httpx.AsyncClient(
            transport=transport, base_url="http://aquaco"
        ) as client:
            adapter = AquaCoAdapter("http://aquaco", client=client)
            inquiry = await adapter.inquire({"account_number": "ACC-1"})
            success = await adapter.pay(
                {
                    "payment_reference": "A-1",
                    "account_number": "ACC-1",
                    "amount": "100.00",
                }
            )
            overpayment = await adapter.pay(
                {
                    "payment_reference": "A-2",
                    "account_number": "ACC-1",
                    "amount": "101.00",
                }
            )
        assert inquiry["bill_amount"] == pytest.approx(100)
        assert success["status"] == "SUCCESS"
        assert overpayment["status"] == "FAILED"
        assert "exceeds" in overpayment["message"].casefold()

    asyncio.run(run())


def test_topupnet_adapter_returns_sent_to_biller_for_accepted():
    async def run():
        topupnet.reset_mock_state()
        transport = httpx.ASGITransport(app=topupnet.app)
        async with httpx.AsyncClient(
            transport=transport, base_url="http://topupnet"
        ) as client:
            adapter = TopUpNetAdapter("http://topupnet", client=client)
            result = await adapter.pay(
                {
                    "payment_reference": "2001",
                    "phone_number": "01000000000",
                    "amount": "50.00",
                }
            )
            assert result["status"] == "SENT_TO_BILLER"
            assert "callback" in result["message"].casefold()
            assert (await adapter.query_status("2001"))["status"] == "SENT_TO_BILLER"

    asyncio.run(run())


def test_topupnet_inquiry_is_explicitly_unsupported():
    adapter = TopUpNetAdapter("http://topupnet")
    with pytest.raises(BillerOperationNotSupportedError, match="does not define"):
        asyncio.run(adapter.inquire({"phone_number": "01000000000"}))


def test_aquaco_unknown_error_code_is_not_misclassified_as_confirmed_failure():
    with pytest.raises(BillerProtocolError, match="Unknown AquaCo response code"):
        AquaCoAdapter._status("UNRECOGNIZED_PROVIDER_CODE")


def test_adapters_raise_the_shared_validation_exception():
    async def run():
        electroco = ElectroCoAdapter("http://electroco")
        aquaco = AquaCoAdapter("http://aquaco")
        topupnet = TopUpNetAdapter("http://topupnet")
        with pytest.raises(BillerValidationError):
            await electroco.pay(
                {"payment_reference": "", "meter_number": "M1", "amount": 1}
            )
        with pytest.raises(BillerValidationError):
            await aquaco.pay(
                {"payment_reference": "P1", "account_number": "", "amount": 1}
            )
        with pytest.raises(BillerValidationError):
            await topupnet.pay(
                {"payment_reference": "P1", "phone_number": "", "amount": 1}
            )

    asyncio.run(run())
