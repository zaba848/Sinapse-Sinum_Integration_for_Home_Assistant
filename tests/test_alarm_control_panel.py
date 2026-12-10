"""Tests for Sinum alarm control panel."""

from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock

import pytest
from homeassistant.components.alarm_control_panel import AlarmControlPanelState
from homeassistant.exceptions import HomeAssistantError

from custom_components.sinum.alarm_control_panel import SinumAlarmZone, async_setup_entry
from custom_components.sinum.api import SinumConnectionError


def _make_zone(zone_id=1, zone_status="disarmed", violated=False, armed=False, **kwargs):
    return {
        "id": zone_id,
        "name": f"Zone {zone_id}",
        "type": "alarm_zone",
        "zone_status": zone_status,
        "armed": armed,
        "violated": violated,
        "enter_time_delay": 15,
        "exit_time_delay": 15,
        "associations": {"inputs": [{"class": "sbus", "id": 10}]},
        **kwargs,
    }


def _make_entity(zone_data, alarm_zones=None):
    coordinator = MagicMock()
    zones = alarm_zones if alarm_zones is not None else {zone_data["id"]: zone_data}
    coordinator.alarm_zones = zones
    entity = SinumAlarmZone(coordinator, zone_data, "test_entry")
    entity.hass = MagicMock()
    entity.async_write_ha_state = MagicMock()
    return entity


class TestAlarmSetup:
    @pytest.mark.asyncio
    async def test_empty_endpoint_adds_no_entities(self):
        coordinator = MagicMock()
        coordinator.client.get_alarm_devices = AsyncMock(return_value=[])
        entry = MagicMock()
        entry.runtime_data = coordinator
        entry.entry_id = "test_entry"
        async_add_entities = MagicMock()

        await async_setup_entry(MagicMock(), entry, async_add_entities)

        async_add_entities.assert_called_once_with([])

    @pytest.mark.asyncio
    async def test_connection_error_adds_no_entities(self):
        coordinator = MagicMock()
        coordinator.client.get_alarm_devices = AsyncMock(side_effect=SinumConnectionError("err"))
        entry = MagicMock()
        entry.runtime_data = coordinator
        entry.entry_id = "test_entry"
        async_add_entities = MagicMock()

        await async_setup_entry(MagicMock(), entry, async_add_entities)

        # async_add_entities is called with empty list (no entities registered)
        added = async_add_entities.call_args[0][0] if async_add_entities.called else []
        assert added == []

    @pytest.mark.asyncio
    async def test_two_zones_create_two_entities(self):
        coordinator = MagicMock()
        coordinator.client.get_alarm_devices = AsyncMock(
            return_value=[_make_zone(1), _make_zone(2, zone_status="armed", armed=True)]
        )
        entry = MagicMock()
        entry.runtime_data = coordinator
        entry.entry_id = "test_entry"
        added = []
        async_add_entities = MagicMock(side_effect=lambda e: added.extend(e))

        await async_setup_entry(MagicMock(), entry, async_add_entities)

        assert len(added) == 2
        assert sorted(coordinator.alarm_zones) == [1, 2]

    @pytest.mark.asyncio
    async def test_cached_zones_are_used_without_second_endpoint_fetch(self):
        coordinator = MagicMock()
        coordinator.alarm_zones = {1: _make_zone(1)}
        coordinator.client.get_alarm_devices = AsyncMock(
            side_effect=SinumConnectionError("transient")
        )
        entry = MagicMock()
        entry.runtime_data = coordinator
        entry.entry_id = "test_entry"
        added = []
        async_add_entities = MagicMock(side_effect=lambda e: added.extend(e))

        await async_setup_entry(MagicMock(), entry, async_add_entities)

        assert len(added) == 1
        coordinator.client.get_alarm_devices.assert_not_awaited()


class TestAlarmZoneState:
    def test_disarmed_state(self):
        zone = _make_zone(zone_status="disarmed", violated=False)
        entity = _make_entity(zone)
        assert entity.alarm_state == AlarmControlPanelState.DISARMED

    def test_armed_state_maps_to_armed_away(self):
        zone = _make_zone(zone_status="armed", armed=True)
        entity = _make_entity(zone)
        assert entity.alarm_state == AlarmControlPanelState.ARMED_AWAY

    def test_violated_state_maps_to_triggered(self):
        zone = _make_zone(zone_status="armed", armed=True, violated=True)
        entity = _make_entity(zone)
        assert entity.alarm_state == AlarmControlPanelState.TRIGGERED

    def test_violated_overrides_armed_status(self):
        # Even if zone_status is "disarmed" but violated, show TRIGGERED
        zone = _make_zone(zone_status="disarmed", violated=True)
        entity = _make_entity(zone)
        assert entity.alarm_state == AlarmControlPanelState.TRIGGERED

    def test_missing_zone_returns_disarmed(self):
        zone = _make_zone(zone_id=99)
        entity = _make_entity(zone, alarm_zones={})  # zone not in coordinator
        assert entity.alarm_state == AlarmControlPanelState.DISARMED

    @pytest.mark.parametrize(
        ("zone_status", "expected"),
        [
            ("exit_time", AlarmControlPanelState.ARMING),
            ("entry_time", AlarmControlPanelState.PENDING),
            ("violated", AlarmControlPanelState.TRIGGERED),
            ("fire", AlarmControlPanelState.TRIGGERED),
            ("emergency", AlarmControlPanelState.TRIGGERED),
            ("flooding", AlarmControlPanelState.TRIGGERED),
        ],
    )
    def test_transitional_and_alarm_statuses(self, zone_status, expected):
        # Seen on a lab board: right after `arm` the zone reports exit_time (armed=True) for the exit delay.
        assert _make_entity(_make_zone(zone_status=zone_status)).alarm_state == expected

    def test_unknown_zone_status_returns_disarmed(self):
        zone = _make_zone(zone_status="unknown_future_state")
        entity = _make_entity(zone)
        assert entity.alarm_state == AlarmControlPanelState.DISARMED


class TestAlarmZoneAttributes:
    def test_extra_attributes_contain_delays(self):
        zone = _make_zone(zone_status="disarmed")
        entity = _make_entity(zone)
        attrs = entity.extra_state_attributes
        assert attrs["entry_delay_s"] == 15
        assert attrs["exit_delay_s"] == 15

    def test_extra_attributes_contain_inputs(self):
        zone = _make_zone()
        entity = _make_entity(zone)
        attrs = entity.extra_state_attributes
        assert "inputs" in attrs
        assert attrs["inputs"] == ["sbus/10"]

    def test_armed_mode_is_an_attribute_when_the_hub_reports_it(self):
        entity = _make_entity(_make_zone(armed_mode="night"))
        assert entity.extra_state_attributes["armed_mode"] == "night"
        assert "armed_mode" not in _make_entity(_make_zone()).extra_state_attributes

    def test_no_inputs_omits_key(self):
        zone = _make_zone()
        zone["associations"] = {"inputs": []}
        entity = _make_entity(zone)
        assert "inputs" not in entity.extra_state_attributes

    def test_missing_delays_omit_keys(self):
        zone = _make_zone()
        zone.pop("enter_time_delay")
        zone.pop("exit_time_delay")
        entity = _make_entity(zone)
        attrs = entity.extra_state_attributes
        assert "entry_delay_s" not in attrs
        assert "exit_delay_s" not in attrs


class TestAlarmZoneIdentity:
    def test_unique_id(self):
        zone = _make_zone(zone_id=5)
        entity = _make_entity(zone)
        assert entity.unique_id == "test_entry_alarm_5"

    def test_no_supported_features(self):
        from homeassistant.components.alarm_control_panel import AlarmControlPanelEntityFeature

        zone = _make_zone()
        entity = _make_entity(zone)
        assert entity.supported_features == AlarmControlPanelEntityFeature.ARM_AWAY

    def test_coordinator_update_writes_state(self):
        zone = _make_zone()
        entity = _make_entity(zone)
        entity._handle_coordinator_update()
        entity.async_write_ha_state.assert_called_once()

    def test_icon(self):
        zone = _make_zone()
        entity = _make_entity(zone)
        assert entity.icon == "mdi:shield-home"


class TestAlarmModes:
    """The hub arms a zone with one command: ARM_HOME and ARM_NIGHT are not offered."""

    def test_only_arm_away_is_offered(self):
        from homeassistant.components.alarm_control_panel import AlarmControlPanelEntityFeature

        features = _make_entity(_make_zone()).supported_features
        assert features == AlarmControlPanelEntityFeature.ARM_AWAY
        assert not features & AlarmControlPanelEntityFeature.ARM_HOME
        assert not features & AlarmControlPanelEntityFeature.ARM_NIGHT

    @pytest.mark.asyncio
    async def test_alarm_arm_away_sends_only_the_pin(self):
        zone = _make_zone(zone_id=1)
        coordinator = MagicMock()
        coordinator.alarm_zones = {1: zone}
        coordinator.client.command_alarm_device = AsyncMock()
        coordinator.client.get_alarm_device = AsyncMock(
            return_value=_make_zone(zone_id=1, zone_status="armed", armed=True)
        )
        coordinator.async_request_refresh = AsyncMock()
        entity = SinumAlarmZone(coordinator, zone, "test_entry")
        entity.async_write_ha_state = MagicMock()

        await entity.async_alarm_arm_away("1234")

        coordinator.client.command_alarm_device.assert_called_once_with(
            1, "arm", {"arm": "1234"}
        )
        # Confirms the new state via a single-zone GET, not a full coordinator refresh.
        coordinator.client.get_alarm_device.assert_called_once_with(1)
        coordinator.async_request_refresh.assert_not_called()
        assert coordinator.alarm_zones[1]["zone_status"] == "armed"
        entity.async_write_ha_state.assert_called_once()

    @pytest.mark.asyncio
    async def test_alarm_arm_falls_back_to_full_refresh_on_confirm_error(self):
        """If the confirmatory single-zone GET fails, fall back to a full refresh."""
        zone = _make_zone(zone_id=1)
        coordinator = MagicMock()
        coordinator.alarm_zones = {1: zone}
        coordinator.client.command_alarm_device = AsyncMock()
        coordinator.client.get_alarm_device = AsyncMock(
            side_effect=SinumConnectionError("transient")
        )
        coordinator.async_request_refresh = AsyncMock()
        entity = SinumAlarmZone(coordinator, zone, "test_entry")
        entity.async_write_ha_state = MagicMock()

        await entity.async_alarm_arm_away("1234")

        coordinator.async_request_refresh.assert_called_once()



def _pin_entity(parent_type: str | None, after_command: dict):
    """An alarm zone whose single-zone GET after the command returns ``after_command``."""
    zone = _make_zone(zone_id=1, parent_id=7)
    coordinator = MagicMock()
    coordinator.alarm_zones = {1: zone}
    coordinator.parent_devices = (
        [] if parent_type is None else [{"id": 7, "type": parent_type, "class": "alarm_system_parent"}]
    )
    coordinator.client.command_alarm_device = AsyncMock()
    coordinator.client.get_alarm_device = AsyncMock(return_value=after_command)
    entity = SinumAlarmZone(coordinator, zone, "test_entry")
    entity.async_write_ha_state = MagicMock()
    return entity


_DISARMED = {"zone_status": "disarmed", "armed": False}
_EXIT_TIME = {"zone_status": "exit_time", "armed": True}
_ARMED = {"zone_status": "armed", "armed": True}


class TestAlarmPinCheck:
    """A virtual alarm system answers HTTP 200 and leaves the zone alone when the PIN is wrong."""

    @pytest.mark.asyncio
    async def test_arm_with_a_wrong_pin_raises(self):
        entity = _pin_entity("virtual_alarm_system", _DISARMED)
        with pytest.raises(HomeAssistantError, match="did not arm the alarm.*PIN"):
            await entity.async_alarm_arm_away("0000")
        entity.async_write_ha_state.assert_called_once()  # the state shown stays what the hub says

    @pytest.mark.asyncio
    async def test_disarm_with_a_wrong_pin_raises(self):
        entity = _pin_entity("virtual_alarm_system", _ARMED)
        with pytest.raises(HomeAssistantError, match="did not disarm the alarm.*PIN"):
            await entity.async_alarm_disarm("0000")

    @pytest.mark.asyncio
    async def test_arm_with_the_right_pin_starts_the_exit_delay(self):
        entity = _pin_entity("virtual_alarm_system", _EXIT_TIME)
        await entity.async_alarm_arm_away("1234")
        assert entity.alarm_state is AlarmControlPanelState.ARMING

    @pytest.mark.asyncio
    async def test_disarm_with_the_right_pin_disarms(self):
        entity = _pin_entity("virtual_alarm_system", _DISARMED)
        await entity.async_alarm_disarm("1234")
        entity.coordinator.client.command_alarm_device.assert_called_once_with(
            1, "disarm", {"disarm": "1234"}
        )
        assert entity.alarm_state is AlarmControlPanelState.DISARMED

    @pytest.mark.asyncio
    @pytest.mark.parametrize("parent_type", ["satel", None])
    async def test_other_systems_are_not_judged_by_the_answer(self, parent_type):
        """A Satel zone follows its panel and may lag, so an unchanged zone is not an error."""
        entity = _pin_entity(parent_type, _DISARMED)
        await entity.async_alarm_arm_away("1234")

    @pytest.mark.asyncio
    async def test_a_missing_pin_is_refused_before_the_hub_is_called(self):
        entity = _pin_entity("virtual_alarm_system", _DISARMED)
        with pytest.raises(HomeAssistantError, match="PIN code is required to disarm"):
            await entity.async_alarm_disarm(None)
        entity.coordinator.client.command_alarm_device.assert_not_called()

    @pytest.mark.asyncio
    async def test_a_hub_error_is_reported(self):
        entity = _pin_entity("virtual_alarm_system", _DISARMED)
        entity.coordinator.client.command_alarm_device.side_effect = SinumConnectionError("down")
        with pytest.raises(HomeAssistantError, match="Cannot arm alarm: down"):
            await entity.async_alarm_arm_away("1234")
