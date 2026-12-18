"""Hard Case 8: a genuinely new adapter is loaded without changing the factory."""

import asyncio
import importlib
import json

from app.integrations.container import build_biller_factory


def test_new_biller_adapter_can_be_added_by_new_module_and_configuration(
    tmp_path, monkeypatch
):
    plugin = tmp_path / "new_biller_plugin.py"
    plugin.write_text(
        """from collections.abc import Mapping\n"""
        """from typing import Any\n"""
        """from app.integrations.base_adapter import BillerAdapter\n"""
        """\n"""
        """class NewBillerAdapter(BillerAdapter):\n"""
        """    def __init__(self, base_url: str, *, timeout: float = 10.0):\n"""
        """        self.base_url = base_url\n"""
        """        self.timeout = timeout\n"""
        """\n"""
        """    async def inquire(self, request: Mapping[str, Any]) -> Mapping[str, Any]:\n"""
        """        return {"status": "SUCCESS", "provider": "NewBiller"}\n"""
        """\n"""
        """    async def pay(self, request: Mapping[str, Any]) -> Mapping[str, Any]:\n"""
        """        return {"status": "SUCCESS", "provider": "NewBiller"}\n"""
        """\n"""
        """    async def query_status(self, payment_ref: str) -> Mapping[str, Any]:\n"""
        """        return {"status": "SUCCESS", "payment_reference": payment_ref}\n""",
        encoding="utf-8",
    )
    monkeypatch.syspath_prepend(str(tmp_path))
    importlib.invalidate_caches()

    config = {
        "billers": [
            {
                "name": "NewBiller",
                "adapter": "new_biller_plugin:NewBillerAdapter",
                "base_url_env": "NEW_BILLER_BASE_URL",
                "default_base_url": "http://127.0.0.1:8999",
                "timeout": 4,
            }
        ]
    }
    config_file = tmp_path / "billers.json"
    config_file.write_text(json.dumps(config), encoding="utf-8")
    monkeypatch.delenv("NEW_BILLER_BASE_URL", raising=False)

    factory = build_biller_factory(config_file)
    adapter = factory.create("newbiller")

    assert factory.registered_billers() == ("newbiller",)
    assert adapter.__class__.__name__ == "NewBillerAdapter"
    assert adapter.base_url == "http://127.0.0.1:8999"
    assert adapter.timeout == 4
    assert asyncio.run(adapter.inquire({"account": "A-1"})) == {
        "status": "SUCCESS",
        "provider": "NewBiller",
    }
