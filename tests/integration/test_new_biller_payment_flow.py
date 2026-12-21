import asyncio
import json
from decimal import Decimal

from app.integrations.container import build_biller_factory
from app.models.accounts import LedgerEntry, User, Wallet
from app.payments.service import process_payment
from app.payments.status import PaymentStatus
from app.wallet.service import balances


def test_new_biller_registered_from_config_can_complete_a_real_payment_flow(
    db_session, sample_service, tmp_path, monkeypatch
):
    plugin = tmp_path / "new_biller_payment_plugin.py"
    plugin.write_text(
        "from collections.abc import Mapping\n"
        "from typing import Any\n"
        "from app.integrations.base_adapter import BillerAdapter\n"
        "class NewBillerAdapter(BillerAdapter):\n"
        "    def __init__(self, base_url: str, *, timeout: float = 10.0):\n"
        "        self.base_url = base_url\n"
        "        self.timeout = timeout\n"
        "    async def inquire(self, request: Mapping[str, Any]) -> Mapping[str, Any]:\n"
        "        return {'status': 'SUCCESS'}\n"
        "    async def pay(self, request: Mapping[str, Any]) -> Mapping[str, Any]:\n"
        "        return {'status': 'SUCCESS', 'message': 'NewBiller accepted payment'}\n"
        "    async def query_status(self, payment_ref: str) -> Mapping[str, Any]:\n"
        "        return {'status': 'SUCCESS', 'payment_reference': payment_ref}\n",
        encoding="utf-8",
    )
    monkeypatch.syspath_prepend(str(tmp_path))
    config_path = tmp_path / "billers.json"
    config_path.write_text(
        json.dumps(
            {
                "billers": [
                    {
                        "name": "TestElectroCo",
                        "adapter": "new_biller_payment_plugin:NewBillerAdapter",
                        "base_url_env": "NEW_BILLER_BASE_URL",
                        "default_base_url": "http://new-biller.test",
                        "timeout": 3,
                    }
                ]
            }
        ),
        encoding="utf-8",
    )
    factory = build_biller_factory(config_path)
    monkeypatch.setattr(
        "app.payments.service.get_biller_factory", lambda: factory
    )

    user = User(
        name="New Biller Customer",
        email="new-biller@example.com",
        phone="01000000888",
    )
    db_session.add(user)
    db_session.flush()
    wallet = Wallet(user_id=user.user_id)
    db_session.add(wallet)
    db_session.flush()
    db_session.add(
        LedgerEntry(
            wallet_id=wallet.wallet_id,
            entry_type="TopUp",
            bucket="available",
            direction="credit",
            amount=Decimal("200.00"),
            reason="Opening test balance",
            reference="NEW-BILLER-OPENING",
        )
    )
    db_session.commit()

    payment = asyncio.run(
        process_payment(
            db=db_session,
            user_id=user.user_id,
            wallet_id=wallet.wallet_id,
            service_id=sample_service.service_id,
            amount=Decimal("50.00"),
            fee=Decimal("0.00"),
            total_amount=Decimal("50.00"),
            idempotency_key="new-biller-payment-flow-001",
            customer_fields={"meter_number": "NEW-123"},
        )
    )

    assert payment.status == PaymentStatus.COMPLETED.value
    wallet_balances = balances(db_session, wallet.wallet_id)
    assert wallet_balances["available"] == Decimal("150.00")
    assert wallet_balances["held"] == Decimal("0.00")
