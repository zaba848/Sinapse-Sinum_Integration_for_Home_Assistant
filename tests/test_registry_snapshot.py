"""Registry snapshot: unique ids, entity ids and device identifiers must not change.

A changed ``unique_id`` orphans the user's entity: its history, customisations
and every automation that names its ``entity_id``. This test boots the
integration for real (the harness of ``test_full_platform_setup.py``) with one
hub and with two hubs, and compares the entity and device registries with
``tests/snapshots/registry_ids.json``. Entries may be added; none may
disappear or change. Entity ids are compared only on the Home Assistant
version the file was made with (the pinned one in requirements-dev.txt):
newer versions build them differently, for example with the area name in front.
Unique ids and device identifiers are compared on every version. When the pin in
requirements-dev.txt moves, a test fails until the file is regenerated, so the
entity id half of the guard cannot switch off unnoticed.

After an intended addition, regenerate the file and review its diff:

    SINUM_UPDATE_UNIQUE_ID_SNAPSHOT=1 python -m pytest tests/test_registry_snapshot.py
"""

from __future__ import annotations

import importlib.metadata
import json
import os
from pathlib import Path
from typing import Any

import pytest
from homeassistant.const import __version__ as HA_VERSION
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er

from tests.test_full_platform_setup import _build_entry, _setup

SNAPSHOT = Path(__file__).parent / "snapshots" / "registry_ids.json"
REQUIREMENTS_DEV = Path(__file__).resolve().parents[1] / "requirements-dev.txt"
PLUGIN = "pytest-homeassistant-custom-component"
UPDATE_ENV = "SINUM_UPDATE_UNIQUE_ID_SNAPSHOT"

pytestmark = [
    pytest.mark.slow,
    pytest.mark.filterwarnings(
        "ignore:coroutine 'AsyncMockMixin._execute_mock_call' was never awaited:RuntimeWarning"
    ),
]

SCENARIOS = {
    "all_buses": [("all_buses_entry", "10.0.0.3")],
    "one_hub": [("full_setup_entry", "10.0.0.1")],
    "two_hubs": [("hub_a_entry", "10.0.0.1"), ("hub_b_entry", "10.0.0.2")],
}

# Parent devices of two classes that share an id, as /parent-devices lists them.
_PARENTS = [
    {
        "class": "wtp_parent_device",
        "id": 1,
        "name": "WTP module",
        "status": "online",
        "version": "1.2.0",
    },
    {
        "class": "sbus_parent_device",
        "id": 1,
        "name": "SBUS module",
        "status": "online",
        "has_messages": True,
    },
    {
        "class": "sbus_parent_device",
        "id": 109,
        "name": "SBUS extension",
        "status": "offline",
        "software_status": "up_to_date",
        "version": "2.0.1",
    },
]


# Entities of types the fixture file does not hold, so that their unique id formats are pinned too.
_OUTPUT_GROUP = {
    "id": 900,
    "type": "thermostat_output_group",
    "name": "Group A",
    "room_id": 2,
    "state": True,
    "enabled": True,
    "mode": "auto",
    "class": "virtual",
    "zones": [1, 2, 3],
}
_VIDEO = [
    {
        "id": 8,
        "type": "light_sensor",
        "name": "Light",
        "illuminance": 335,
        "parent_id": 2,
        "status": "online",
    },
    {
        "id": 20,
        "type": "nvr_camera",
        "name": "Driveway",
        "status": "online",
        "parent_id": 9,
        "channel": 1,
        "last_detection": {"type": "human", "time": "2026-12-09T10:00:00Z"},
    },
]
_AUTOMATION = {"id": 3, "name": "Morning", "status": "active"}
# Unique id formats that only the all_buses scenario pins (final review T1).
_EXTRA_UNIQUE_IDS = (
    "all_buses_entry_automation_3_status",
    "all_buses_entry_virtual_900_output_group",
    "all_buses_entry_hub_wifi_signal",
    "all_buses_entry_video_8_illuminance",
    "all_buses_entry_video_20_last_detection",
)


def _bus_devices(fixtures: dict[str, Any], bus: str) -> list[dict[str, Any]]:
    """Every fixture device of one bus, with ids made unique within the bus."""
    devices: list[dict[str, Any]] = []
    for key in sorted(fixtures):
        value = fixtures[key]
        if key.startswith(f"{bus}_") and isinstance(value, dict) and "id" in value:
            device = dict(value)
            while any(other["id"] == device["id"] for other in devices):
                device["id"] += 1000
            devices.append(device)
    return devices


def _all_buses(client, fixtures: dict[str, Any]):
    """The conftest client, serving every device of the fixture file and some parents."""
    stores = {
        bus: _bus_devices(fixtures, bus)
        for bus in ("virtual", "wtp", "sbus", "lora", "modbus", "slink")
    }
    stores["virtual"].append(dict(_OUTPUT_GROUP))
    stores["video"] = [dict(device) for device in _VIDEO]
    for bus, devices in stores.items():
        getattr(client, f"get_{bus}_devices").return_value = devices
        by_id = {device["id"]: device for device in devices}
        getattr(client, f"get_{bus}_device").side_effect = lambda device_id, by_id=by_id: dict(
            by_id[device_id]
        )
    client.get_parent_devices.return_value = [dict(parent) for parent in _PARENTS]
    client.get_automations.return_value = [dict(_AUTOMATION)]
    client.get_hub_info.return_value = {
        "version": "1.24.0-alpha.1",
        "uptime": 123,
        "wifi": {"signal": -55},
    }
    return client


def _registry_ids(hass, entry_ids: list[str]) -> dict[str, Any]:
    ent_reg = er.async_get(hass)
    dev_reg = dr.async_get(hass)
    entities: dict[str, str] = {}
    devices: set[str] = set()
    for entry_id in entry_ids:
        for entity in er.async_entries_for_config_entry(ent_reg, entry_id):
            entities[entity.unique_id] = entity.entity_id
        for device in dr.async_entries_for_config_entry(dev_reg, entry_id):
            devices.update(f"{domain}:{ident}" for domain, ident in device.identifiers)
    return {"entities": dict(sorted(entities.items())), "devices": sorted(devices)}


def _problems(
    expected: dict[str, Any], actual: dict[str, Any], *, entity_ids: bool = True
) -> list[str]:
    problems = []
    for unique_id, entity_id in expected["entities"].items():
        current = actual["entities"].get(unique_id)
        if current is None:
            problems.append(f"missing unique_id {unique_id} (was {entity_id})")
        elif entity_ids and current != entity_id:
            problems.append(f"entity_id of {unique_id} changed: {entity_id} -> {current}")
    for identifier in sorted(set(expected["devices"]) - set(actual["devices"])):
        problems.append(f"missing device identifier {identifier}")
    return problems


def _load() -> dict[str, Any]:
    if not SNAPSHOT.exists():
        return {}
    return json.loads(SNAPSHOT.read_text(encoding="utf-8"))


def _store(scenario: str, ids: dict[str, Any]) -> None:
    data = _load()
    data[scenario] = ids
    data["homeassistant"] = HA_VERSION
    SNAPSHOT.parent.mkdir(exist_ok=True)
    SNAPSHOT.write_text(json.dumps(data, indent=2, sort_keys=True) + "\n", encoding="utf-8")


@pytest.mark.parametrize("scenario", sorted(SCENARIOS))
async def test_registry_ids_match_snapshot(
    hass, enable_custom_integrations, mock_client, fixtures, scenario
):
    client = _all_buses(mock_client, fixtures) if scenario == "all_buses" else mock_client
    entries = [_build_entry(entry_id=entry_id, host=host) for entry_id, host in SCENARIOS[scenario]]
    for entry in entries:
        await _setup(hass, entry, client)

    actual = _registry_ids(hass, [entry.entry_id for entry in entries])
    assert actual["entities"], "the harness registered no entities"

    if os.environ.get(UPDATE_ENV) == "1":
        _store(scenario, actual)
        return

    snapshot = _load()
    expected = snapshot.get(scenario)
    assert expected is not None, f"no snapshot for {scenario}: run with {UPDATE_ENV}=1"
    problems = _problems(expected, actual, entity_ids=snapshot.get("homeassistant") == HA_VERSION)
    assert not problems, "registry changed:\n" + "\n".join(problems[:50])


def test_the_snapshot_pins_the_unique_id_formats_outside_the_fixture_file():
    entities = _load()["all_buses"]["entities"]

    assert [unique_id for unique_id in _EXTRA_UNIQUE_IDS if unique_id not in entities] == []


def _pinned_plugin(requirements: str) -> str | None:
    for line in requirements.splitlines():
        name, sep, version = line.partition("==")
        if sep and name.strip() == PLUGIN:
            return version.split("#")[0].strip()
    return None


def test_the_snapshot_was_made_on_the_pinned_home_assistant():
    # Entity ids are compared only on the version the snapshot was made with: a pin bump without a
    # regeneration would switch that half of the guard off for good, with every test green.
    pinned = _pinned_plugin(REQUIREMENTS_DEV.read_text(encoding="utf-8"))
    assert pinned, f"{PLUGIN} is not pinned in requirements-dev.txt"
    installed = importlib.metadata.version(PLUGIN)
    if installed != pinned:
        pytest.skip(f"{PLUGIN} {installed} is not the pinned {pinned}: entity ids are not compared")
    assert _load()["homeassistant"] == HA_VERSION, (
        f"requirements-dev.txt pins Home Assistant {HA_VERSION}, the snapshot was made on "
        f"{_load()['homeassistant']}: regenerate it with {UPDATE_ENV}=1 and review the diff"
    )


def test_pinned_plugin_reads_the_requirement_line():
    assert (
        _pinned_plugin(f"# comment\n{PLUGIN}==0.13.316  # pins HA\nruff==0.16.10\n") == "0.13.316"
    )
    assert _pinned_plugin("ruff==0.16.10\n") is None


def test_problems_lists_missing_changed_and_device_entries():
    expected = {"entities": {"a": "sensor.a", "b": "sensor.b"}, "devices": ["sinum:x", "sinum:y"]}
    actual = {"entities": {"a": "sensor.a_2", "c": "sensor.c"}, "devices": ["sinum:x", "sinum:z"]}

    assert _problems(expected, actual) == [
        "entity_id of a changed: sensor.a -> sensor.a_2",
        "missing unique_id b (was sensor.b)",
        "missing device identifier sinum:y",
    ]


def test_problems_can_skip_entity_ids():
    expected = {"entities": {"a": "sensor.a", "b": "sensor.b"}, "devices": []}
    actual = {"entities": {"a": "sensor.room_a"}, "devices": []}

    assert _problems(expected, actual, entity_ids=False) == ["missing unique_id b (was sensor.b)"]


def test_problems_allows_additions():
    expected = {"entities": {"a": "sensor.a"}, "devices": ["sinum:x"]}
    actual = {"entities": {"a": "sensor.a", "b": "sensor.b"}, "devices": ["sinum:x", "sinum:y"]}

    assert _problems(expected, actual) == []
