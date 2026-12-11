"""Home Assistant APIs that newer releases deprecate, kept out of the integration.

`DeviceRegistry.async_get_device` is deprecated since device identifiers stopped being unique across config
entries (it logs a warning for custom integrations and stops working in Home Assistant 2027.8). Its
replacements (`async_get_device_by_identifier`) do not exist in 2024.12, the declared minimum, so the
integration looks devices up through its own config entry instead.

`CONCENTRATION_PARTS_PER_MILLION` is deprecated since 2026.10 (removed in 2027.8) for `UnitOfRatio`, which 2024.12
does not have; the integration uses its own "ppm" constant.
"""

from __future__ import annotations

import ast
from pathlib import Path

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
