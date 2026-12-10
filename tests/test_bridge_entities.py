"""Entities of the Home Assistant bridge: a status sensor and a hub event entity."""

from __future__ import annotations

import json
from unittest.mock import MagicMock

import pytest
from homeassistant.const import EntityCategory

from custom_components.sinum._bridge_model import parse_bridge_event
from custom_components.sinum.const import BRIDGE_VERSION
from custom_components.sinum.event import async_setup_entry as event_setup
from custom_components.sinum.event_bridge import SinumBridgeEvent, build_bridge_events
from custom_components.sinum.sensor import async_setup_entry as sensor_setup
from custom_components.sinum.sensor_bridge import SinumBridgeStatusSensor, build_bridge_sensors


def _coordinator(bridge_id: int | None = 93, status: str = "#1 init ok: bridge 1.0.0, add"):
    c = MagicMock()
    c.bridge_device_id = bridge_id
    c.hub_info = {"name": "TestHub"}
    c.virtual_devices = {}
    if bridge_id is not None:
        c.virtual_devices[bridge_id] = {
            "id": bridge_id,
            "integration_version": BRIDGE_VERSION,
            "elements": [
                {"name": "status", "value": status},
                {"name": "event", "value": ""},
            ],
        }
    c.remove_listener = MagicMock()
    c.add_bridge_listener = MagicMock(return_value=c.remove_listener)
    return c


class TestParseBridgeEvent:
    def test_keeps_the_known_keys(self):
        text = json.dumps({"seq": 3, "name": "doorbell", "payload": {"a": 1}, "time": 5, "x": 1})
        assert parse_bridge_event(text) == {
            "seq": 3,
            "name": "doorbell",
            "payload": {"a": 1},
            "time": 5,
        }

    @pytest.mark.parametrize("text", ["", "not json", "[1]", '{"seq": 1}', '{"name": 5}'])
    def test_rejects_anything_without_a_name(self, text):
        assert parse_bridge_event(text) is None


class TestStatusSensor:
    def test_reads_the_status_element(self):
        sensor = SinumBridgeStatusSensor(_coordinator(), "entry")
        assert sensor.native_value == "#1 init ok: bridge 1.0.0, add"

    def test_long_status_is_cut_to_the_state_limit(self):
        sensor = SinumBridgeStatusSensor(_coordinator(status="x" * 400), "entry")
        assert len(sensor.native_value) == 255

    def test_empty_status_is_unknown(self):
        assert SinumBridgeStatusSensor(_coordinator(status=""), "entry").native_value is None

    def test_identity_and_category(self):
        sensor = SinumBridgeStatusSensor(_coordinator(), "entry")
        assert sensor.unique_id == "entry_bridge_status"
        assert sensor.translation_key == "bridge_status"
        assert sensor.entity_category == EntityCategory.DIAGNOSTIC

    def test_sits_on_its_own_device_below_the_hub(self):
        info = SinumBridgeStatusSensor(_coordinator(), "entry").device_info
        assert info["identifiers"] == {("sinum", "entry_bridge")}
        assert info["via_device"] == ("sinum", "entry_hub")
        assert info["sw_version"] == BRIDGE_VERSION
        assert info["name"] == "Home Assistant bridge"

    def test_unavailable_when_the_bridge_is_gone(self):
        coordinator = _coordinator()
        sensor = SinumBridgeStatusSensor(coordinator, "entry")
        coordinator.bridge_device_id = None
        assert sensor.available is False
        assert sensor.native_value is None

    @pytest.mark.asyncio
    async def test_writes_state_when_the_status_changes_and_unsubscribes(self):
        coordinator = _coordinator()
        sensor = SinumBridgeStatusSensor(coordinator, "entry")
        sensor.hass = MagicMock()
        sensor.async_write_ha_state = MagicMock()
        await sensor.async_added_to_hass()
        listener = coordinator.add_bridge_listener.call_args.args[0]

        listener("event", "{}")
        sensor.async_write_ha_state.assert_not_called()
        listener("status", "#2 notify ok: info")
        sensor.async_write_ha_state.assert_called_once()

        sensor._call_on_remove_callbacks()
        coordinator.remove_listener.assert_called_once()


class TestHubEvent:
    def _entity(self, coordinator=None):
        entity = SinumBridgeEvent(coordinator or _coordinator(), "entry")
        entity.async_write_ha_state = MagicMock()
        return entity

    def test_identity(self):
        entity = self._entity()
        assert entity.unique_id == "entry_bridge_event"
        assert entity.translation_key == "bridge_event"
        assert entity.event_types == ["hub_event"]
        assert entity.device_info["identifiers"] == {("sinum", "entry_bridge")}

    @pytest.mark.asyncio
    async def test_hub_event_fires_with_its_data(self):
        coordinator = _coordinator()
        entity = self._entity(coordinator)
        entity.hass = MagicMock()
        await entity.async_added_to_hass()
        listener = coordinator.add_bridge_listener.call_args.args[0]

        listener("event", json.dumps({"seq": 1, "name": "doorbell", "payload": {"floor": 2}}))

        attributes = entity.state_attributes
        assert attributes["event_type"] == "hub_event"
        assert attributes["name"] == "doorbell"
        assert attributes["payload"] == {"floor": 2}
        entity.async_write_ha_state.assert_called_once()

    @pytest.mark.asyncio
    async def test_other_elements_and_garbage_do_not_fire(self):
        coordinator = _coordinator()
        entity = self._entity(coordinator)
        entity.hass = MagicMock()
        await entity.async_added_to_hass()
        listener = coordinator.add_bridge_listener.call_args.args[0]

        listener("status", json.dumps({"name": "x"}))
        listener("event", "not json")

        entity.async_write_ha_state.assert_not_called()

    @pytest.mark.asyncio
    async def test_unsubscribes_on_removal(self):
        coordinator = _coordinator()
        entity = self._entity(coordinator)
        entity.hass = MagicMock()
        await entity.async_added_to_hass()
        entity._call_on_remove_callbacks()
        coordinator.remove_listener.assert_called_once()


class TestBuilders:
    def test_one_entity_each_when_the_bridge_is_installed(self):
        assert len(build_bridge_sensors(_coordinator(), "entry")) == 1
        assert len(build_bridge_events(_coordinator(), "entry")) == 1

    def test_nothing_without_the_bridge(self):
        assert build_bridge_sensors(_coordinator(bridge_id=None), "entry") == []
        assert build_bridge_events(_coordinator(bridge_id=None), "entry") == []


class TestPlatformsAddThem:
    @pytest.mark.asyncio
    async def test_sensor_and_event_platforms_include_the_bridge_entities(self, mock_client):
        coordinator = _coordinator()
        coordinator.client = mock_client
        for name in (
            "wtp_devices",
            "sbus_devices",
            "lora_devices",
            "cdm_devices",
            "ocpp_devices",
            "modbus_devices",
            "video_devices",
            "slink_devices",
            "ocpp_parent_devices",
        ):
            setattr(coordinator, name, {})
        coordinator.schedules = []
        coordinator.variables = []
        coordinator.automations = []
        coordinator.data = {}
        entry = MagicMock()
        entry.runtime_data = coordinator
        entry.entry_id = "entry"

        for setup, cls in (
            (sensor_setup, SinumBridgeStatusSensor),
            (event_setup, SinumBridgeEvent),
        ):
            added = await _run_setup(setup, entry)
            assert any(isinstance(e, cls) for e in added), cls.__name__


async def _run_setup(setup, entry) -> list:
    added: list = []
    await setup(MagicMock(), entry, lambda e, **_: added.extend(e))
    return added
