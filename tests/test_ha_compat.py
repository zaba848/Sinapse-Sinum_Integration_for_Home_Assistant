"""Home Assistant APIs that newer releases deprecate, kept out of the integration.

`DeviceRegistry.async_get_device` is deprecated since device identifiers stopped being unique across config
entries (it logs a warning for custom integrations and stops working in Home Assistant 2027.8). Its
replacements (`async_get_device_by_identifier`) do not exist in 2024.12, the declared minimum, so the
integration looks devices up through its own config entry instead.

`CONCENTRATION_PARTS_PER_MILLION` is deprecated since 2026.10 (removed in 2027.8) for `UnitOfRatio`, which 2024.12
does not have; the integration uses its own "ppm" constant.

Home Assistant 2024.12 adds turn_on/turn_off to a climate entity whose modes include off and logs "Please create
a bug report" for each one, unless the class sets `_enable_turn_on_off_backwards_compatibility = False`; 2025.1
dropped that shim and ignores the attribute.
"""

from __future__ import annotations

import ast
import importlib
import logging
from pathlib import Path

import pytest
from homeassistant.components.climate import ClimateEntity

from tests.test_full_platform_setup import _build_entry, _setup

PACKAGE = Path(__file__).resolve().parents[1] / "custom_components" / "sinum"
DEPRECATED_CALLS = {"async_get_device"}
DEPRECATED_NAMES = {"CONCENTRATION_PARTS_PER_MILLION"}


def _calls(path: Path) -> set[str]:
    return {
        node.func.attr
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8")))
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
    }


def test_the_integration_calls_no_deprecated_registry_lookup() -> None:
    found = {
        path.name: sorted(_calls(path) & DEPRECATED_CALLS)
        for path in sorted(PACKAGE.glob("*.py"))
        if _calls(path) & DEPRECATED_CALLS
    }
    assert found == {}


def _names(path: Path) -> set[str]:
    found: set[str] = set()
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
        if isinstance(node, ast.ImportFrom):
            found.update(alias.name for alias in node.names)
        elif isinstance(node, ast.Attribute):
            found.add(node.attr)
    return found


def test_the_integration_uses_no_deprecated_home_assistant_constant() -> None:
    found = {
        path.name: sorted(_names(path) & DEPRECATED_NAMES)
        for path in sorted(PACKAGE.glob("*.py"))
        if _names(path) & DEPRECATED_NAMES
    }
    assert found == {}


def _climate_classes() -> list[type]:
    found: list[type] = []
    for path in sorted(PACKAGE.glob("climate*.py")):
        module = importlib.import_module(f"custom_components.sinum.{path.stem}")
        found.extend(
            obj
            for obj in vars(module).values()
            if isinstance(obj, type)
            and issubclass(obj, ClimateEntity)
            and obj.__module__ == module.__name__
        )
    return found


def test_every_climate_entity_opts_out_of_the_turn_on_off_shim() -> None:
    classes = _climate_classes()
    assert len(classes) >= 5
    assert [
        cls.__name__
        for cls in classes
        if getattr(cls, "_enable_turn_on_off_backwards_compatibility", True) is not False
    ] == []


@pytest.mark.slow
async def test_no_climate_entity_asks_for_a_bug_report(
    hass, enable_custom_integrations, mock_client, caplog
) -> None:
    caplog.set_level(logging.WARNING, logger="homeassistant.components.climate")
    await _setup(hass, _build_entry(), mock_client)

    assert hass.states.async_entity_ids("climate")
    assert [
        record.getMessage()
        for record in caplog.records
        if record.name == "homeassistant.components.climate" and "bug report" in record.getMessage()
    ] == []
