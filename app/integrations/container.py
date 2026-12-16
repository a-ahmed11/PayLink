"""Configuration-driven composition root for biller adapters."""

import json
import os
from functools import lru_cache
from importlib import import_module
from pathlib import Path
from typing import Any

from app.integrations.base_adapter import BillerAdapter
from app.integrations.biller_factory import BillerFactory

DEFAULT_CONFIG_PATH = Path(__file__).resolve().parents[2] / "config" / "billers.json"


def _load_adapter_class(import_path: str) -> type[BillerAdapter]:
    try:
        module_name, class_name = import_path.split(":", maxsplit=1)
        module = import_module(module_name)
        adapter_class = getattr(module, class_name)
    except (ValueError, ImportError, AttributeError) as exc:
        raise ValueError(f"Invalid adapter import path: {import_path}") from exc
    if not isinstance(adapter_class, type) or not issubclass(
        adapter_class, BillerAdapter
    ):
        raise TypeError(f"Configured class is not a BillerAdapter: {import_path}")
    return adapter_class


def _resolve_entry(entry: dict[str, Any]) -> tuple[str, BillerAdapter]:
    name = entry.get("name")
    if not isinstance(name, str) or not name.strip():
        raise ValueError("Each biller configuration requires a non-empty name")

    selected = entry
    variants = entry.get("variants")
    variant_env = entry.get("variant_env")
    if variants is not None:
        if not isinstance(variants, dict) or not variants:
            raise ValueError(f"Biller '{name}' variants must be a non-empty object")
        selected_variant = os.getenv(
            variant_env, entry.get("default_variant", "")
        ).casefold()
        try:
            selected = variants[selected_variant]
        except KeyError as exc:
            raise ValueError(
                f"Unsupported variant '{selected_variant}' for biller '{name}'"
            ) from exc

    import_path = selected.get("adapter")
    if not isinstance(import_path, str) or not import_path.strip():
        raise ValueError(f"Biller '{name}' has no adapter import path")
    adapter_class = _load_adapter_class(import_path)

    base_url_env = entry.get("base_url_env")
    base_url = os.getenv(base_url_env, entry.get("default_base_url"))
    if not isinstance(base_url, str) or not base_url.strip():
        raise ValueError(f"Biller '{name}' has no configured base URL")

    kwargs: dict[str, Any] = {
        "base_url": base_url,
        "timeout": float(entry.get("timeout", 10)),
    }
    for argument, environment_name in selected.get("constructor_env", {}).items():
        kwargs[argument] = os.getenv(environment_name, "")

    return name, adapter_class(**kwargs)


def build_biller_factory(config_path: str | Path | None = None) -> BillerFactory:
    """Build an adapter registry from JSON config and environment values.

    Adding a new biller requires a concrete adapter module and a configuration
    entry; the Factory and this composition root do not need provider-specific
    branches.
    """
    path = Path(config_path) if config_path is not None else DEFAULT_CONFIG_PATH
    try:
        configuration = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ValueError(f"Could not load biller config: {path}") from exc
    entries = configuration.get("billers")
    if not isinstance(entries, list) or not entries:
        raise ValueError("Biller configuration must contain a non-empty 'billers' list")

    adapters: dict[str, BillerAdapter] = {}
    for entry in entries:
        if not isinstance(entry, dict):
            raise ValueError("Each biller configuration entry must be an object")
        name, adapter = _resolve_entry(entry)
        adapters[name] = adapter
    return BillerFactory(adapters)


@lru_cache(maxsize=1)
def get_biller_factory() -> BillerFactory:
    """Return one configured adapter registry for dependency injection."""
    return build_biller_factory()
