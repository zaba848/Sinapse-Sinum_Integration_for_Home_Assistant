"""Where entities and their helpers live after the split of the large platform modules.

A pure move keeps every name in one module: it is defined in its new module, no longer defined in the old one,
and nothing imports it from the old one (no re-export left behind). Read from the source, so a missing module
fails the test instead of erroring at import.
"""

from __future__ import annotations

import ast
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
PACKAGE = ROOT / "custom_components" / "sinum"

# (new module, old module, names moved from the old module to the new one)
MOVES: tuple[tuple[str, str, tuple[str, ...]], ...] = (
    (
        "binary_sensor_bus_descriptions",
        "binary_sensor",
        (
            "SinumBinarySensorDescription",
            "BINARY_SENSOR_TYPES",
            "_WTP_TYPE_TO_DESCRIPTION",
            "SBUS_BINARY_SENSOR_TYPES",
            "_SBUS_TYPE_TO_DESCRIPTION",
            "LORA_BINARY_SENSOR_TYPES",
            "_LORA_TYPE_TO_DESCRIPTION",
            "_CDM_STATE_KEYS",
            "_CDM_TYPE_TO_DESCRIPTION",
            "_cdm_flag",
            "_CDM_FLAG_SENSORS",
            "_TARGET_REACHED_WTP",
            "_TARGET_REACHED_CDM",
            "_TARGET_REACHED_SBUS",
        ),
    ),
    (
        "binary_sensor_bus",
        "binary_sensor",
        (
            "_fan_coil_gear_active",
            "_needs_target_reached",
            "_add_sensors_for_bus",
            "_add_bus_binary_sensors",
            "_add_cdm_flag_sensors",
            "SinumBinarySensor",
        ),
    ),
    ("binary_sensor_parent", "binary_sensor", ("_add_parent_binary_sensors",)),
    ("sensor_weather", "sensor_virtual", ("WEATHER_SENSORS", "SinumWeatherSensor")),
    ("sensor_energy_center", "sensor_virtual", ("ENERGY_SENSORS", "SinumEnergySensor")),
    ("sensor_automation", "sensor_virtual", ("SinumAutomationStatusSensor",)),
    (
        "_entity_helpers",
        "coordinator",
        ("SinumDeviceAvailableMixin", "_effective_hub_name", "hub_prefixed_name", "via_device_for"),
    ),
)

# A platform module keeps only what Home Assistant loads from it.
PLATFORM_ENTRY_POINTS = {"binary_sensor": {"PARALLEL_UPDATES", "async_setup_entry"}}


def _tree(path: Path) -> ast.Module:
    return ast.parse(path.read_text(encoding="utf-8")) if path.exists() else ast.Module([], [])


def _defined(module: str) -> set[str]:
    names: set[str] = set()
    for node in _tree(PACKAGE / f"{module}.py").body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            names.add(node.name)
        elif isinstance(node, ast.Assign):
            names.update(t.id for t in node.targets if isinstance(t, ast.Name))
        elif isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name):
            names.add(node.target.id)
    return names


def _imported_from(path: Path, module: str) -> set[str]:
    """Names a file imports from the package's `module`, relative or absolute, at any depth."""
    absolute = f"custom_components.sinum.{module}"
    return {
        alias.name
        for node in ast.walk(_tree(path))
        if isinstance(node, ast.ImportFrom)
        and (node.module == absolute or (node.level == 1 and node.module == module))
        for alias in node.names
    }


def _python_files() -> list[Path]:
    return sorted([*PACKAGE.glob("*.py"), *(ROOT / "tests").rglob("*.py")])


@pytest.mark.parametrize(("new", "old", "names"), MOVES, ids=[f"{m[1]}->{m[0]}" for m in MOVES])
def test_moved_names_are_defined_in_their_new_module_only(new, old, names):
    assert set(names) - _defined(new) == set()
    assert set(names) & _defined(old) == set()


@pytest.mark.parametrize(("new", "old", "names"), MOVES, ids=[f"{m[1]}->{m[0]}" for m in MOVES])
def test_nothing_imports_a_moved_name_from_its_old_module(new, old, names):
    stale = {
        str(path.relative_to(ROOT)): sorted(_imported_from(path, old) & set(names))
        for path in _python_files()
    }
    assert {path: found for path, found in stale.items() if found} == {}


@pytest.mark.parametrize("module", sorted(PLATFORM_ENTRY_POINTS))
def test_a_platform_module_keeps_only_its_entry_points(module):
    assert _defined(module) == PLATFORM_ENTRY_POINTS[module]
