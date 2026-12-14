import json

from app.integrations.aquaco_adapter import AquaCoAdapter
from app.integrations.container import build_biller_factory, get_biller_factory
from app.integrations.electroco_adapter import ElectroCoAdapter
from app.integrations.electroco_v2_adapter import ElectroCoV2Adapter
from app.integrations.topupnet_adapter import TopUpNetAdapter


def test_default_factory_registers_three_local_mock_adapters(monkeypatch):
    for key in (
        "ELECTROCO_BASE_URL",
        "AQUACO_BASE_URL",
        "TOPUPNET_BASE_URL",
        "ELECTROCO_API_VERSION",
        "ELECTROCO_V2_SIGNING_SECRET",
    ):
        monkeypatch.delenv(key, raising=False)
    factory = build_biller_factory()
    assert factory.registered_billers() == ("aquaco", "electroco", "topupnet")
    assert isinstance(factory.create("ElectroCo"), ElectroCoAdapter)
    assert isinstance(factory.create("AquaCo"), AquaCoAdapter)
    assert isinstance(factory.create("TopUpNet"), TopUpNetAdapter)


def test_factory_selects_configured_electroco_v2(monkeypatch):
    monkeypatch.setenv("ELECTROCO_API_VERSION", "v2")
    monkeypatch.setenv("ELECTROCO_V2_SIGNING_SECRET", "dev-secret")
    assert isinstance(build_biller_factory().create("ElectroCo"), ElectroCoV2Adapter)


def test_factory_requires_secret_when_v2_selected(monkeypatch):
    monkeypatch.setenv("ELECTROCO_API_VERSION", "v2")
    monkeypatch.delenv("ELECTROCO_V2_SIGNING_SECRET", raising=False)
    try:
        build_biller_factory()
    except Exception as exc:
        assert "signing_secret" in str(exc)
    else:
        raise AssertionError("Expected missing v2 secret to be rejected")


def test_new_biller_can_be_added_only_through_configuration(tmp_path):
    config = {
        "billers": [
            {
                "name": "NewBiller",
                "adapter": "app.integrations.electroco_adapter:ElectroCoAdapter",
                "base_url_env": "NEW_BILLER_URL",
                "default_base_url": "http://127.0.0.1:8999",
            }
        ]
    }
    config_file = tmp_path / "billers.json"
    config_file.write_text(json.dumps(config), encoding="utf-8")
    factory = build_biller_factory(config_file)
    assert factory.registered_billers() == ("newbiller",)
    assert isinstance(factory.create("NewBiller"), ElectroCoAdapter)


def test_get_factory_cache_can_be_cleared(monkeypatch):
    monkeypatch.setenv("ELECTROCO_API_VERSION", "v1")
    get_biller_factory.cache_clear()
    first = get_biller_factory()
    second = get_biller_factory()
    assert first is second
    get_biller_factory.cache_clear()
