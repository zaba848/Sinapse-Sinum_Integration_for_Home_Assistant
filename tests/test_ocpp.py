"""OCPP car chargers (bus ``ocpp``, Sinum API 1.26): client, coordinator, sensors, switches.

Built from the API documentation (OpenAPI 1.26.0, Device.OCPP.CarCharger / Parent.OCPP). The lab
boards run firmware 1.26.0-alpha.7 to alpha.10, which answers 404 on /devices/ocpp, so nothing here has been
checked against a real charger yet.
"""

from __future__ import annotations

import json as _json
from contextlib import asynccontextmanager
from unittest.mock import AsyncMock, MagicMock, patch

import aiohttp
import pytest
from homeassistant.components.sensor import SensorDeviceClass
from homeassistant.exceptions import HomeAssistantError

from custom_components.sinum._ocpp_helpers import (
    car_chargers,
    charge_point,
    ocpp_command_method,
    ocpp_device_info,
)
from custom_components.sinum.api import SinumClient, SinumNotSupportedError
from custom_components.sinum.binary_sensor_ocpp import (
    OCPP_BINARY_SENSORS,
    SinumOcppBinarySensor,
    build_ocpp_binary_sensors,
)
from custom_components.sinum.coordinator import SinumCoordinator
from custom_components.sinum.sensor_ocpp import (
    OCPP_SENSORS,
    SinumOcppSensor,
    build_ocpp_sensor_entities,
)
from custom_components.sinum.switch_ocpp import (
    SinumOcppAutoChargeSwitch,
    SinumOcppChargingSwitch,
    build_ocpp_switches,
)

BASE = "http://10.0.1.1"


def _charger(**extra) -> dict:
    return {
        "id": 5,
        "type": "car_charger",
        "name": "Garage charger",
        "status": "online",
        "parent_id": 40,
        "charge_point_id": "CP-001",
        "software_version": "1.2.3",
        "connector_id": 1,
        "connector_status": "charging",
        "phase_1": {"active_power": 3680000, "voltage": 230000, "current": 16000},
        "phase_2": {"active_power": 3680000, "voltage": 231000, "current": 16000},
        "phase_3": {"active_power": 3680000, "voltage": 229000, "current": 16000},
        "charge_power": 11040000,
        "temperature": 352,
        "soc": 64,
        "energy_charged_total": 120500,
        "energy_charged_today": 11000,
    } | extra


def _charge_point(**extra) -> dict:
    return {
        "id": 40,
        "class": "ocpp_parent_device",
        "charge_point_id": "CP-001",
        "auto_charge": False,
    } | extra


def _coordinator(charger: dict | None = None, point: dict | None = None) -> MagicMock:
    coordinator = MagicMock()
    coordinator.ocpp_devices = {5: charger if charger is not None else _charger()}
    coordinator.parent_devices = [point if point is not None else _charge_point()]
    coordinator.client.command_device = AsyncMock(return_value={"connector_status": "charging"})
    coordinator.client.patch_ocpp_parent = AsyncMock(return_value={"auto_charge": True})
    return coordinator


def _wire(entity):
    entity.hass = MagicMock()
    entity.async_write_ha_state = MagicMock()
    return entity


# ---------------------------------------------------------------------------- client


@asynccontextmanager
async def _fake_timeout(*args, **kwargs):
    yield


def _response(status: int, data: object = None) -> MagicMock:
    resp = MagicMock()
    resp.status = status
    resp.read = AsyncMock(return_value=_json.dumps(data if data is not None else {}).encode())
    return resp


def _client(*responses: MagicMock) -> tuple[SinumClient, MagicMock]:
    session = MagicMock(spec=aiohttp.ClientSession)
    session.request = AsyncMock(side_effect=list(responses))
    return SinumClient("10.0.1.1", session, api_token="tok"), session


class TestClient:
    async def test_list_chargers(self):
        client, session = _client(_response(200, {"data": [{"id": 5}, {"id": 6}]}))
        with patch("custom_components.sinum.api.asyncio.timeout", _fake_timeout):
            assert await client.get_ocpp_devices() == [{"id": 5}, {"id": 6}]
        assert session.request.await_args.args[:2] == ("GET", f"{BASE}/api/v1/devices/ocpp")

    async def test_get_one_charger(self):
        client, session = _client(_response(200, {"data": {"id": 5, "soc": 80}}))
        with patch("custom_components.sinum.api.asyncio.timeout", _fake_timeout):
            assert (await client.get_ocpp_device(5))["soc"] == 80
        assert session.request.await_args.args[:2] == ("GET", f"{BASE}/api/v1/devices/ocpp/5")

    async def test_firmware_without_ocpp_is_not_supported(self):
        client, _ = _client(_response(404))
        with (
            patch("custom_components.sinum.api.asyncio.timeout", _fake_timeout),
            pytest.raises(SinumNotSupportedError),
        ):
            await client.get_ocpp_devices()

    async def test_auto_charge_is_patched_on_the_charge_point(self):
        client, session = _client(_response(200, {"data": {"id": 40, "auto_charge": True}}))
        with patch("custom_components.sinum.api.asyncio.timeout", _fake_timeout):
            result = await client.patch_ocpp_parent(40, {"auto_charge": True})
        call = session.request.await_args
        assert call.args[:2] == ("PATCH", f"{BASE}/api/v1/parent-devices/ocpp/40")
        assert call.kwargs["json"] == {"auto_charge": True}
        assert result["auto_charge"] is True

    @pytest.mark.parametrize("command", ["start_charge", "stop_charge"])
    async def test_charge_commands_use_the_command_endpoint(self, command):
        client, session = _client(_response(200, {"data": {"id": 5}}))
        with patch("custom_components.sinum.api.asyncio.timeout", _fake_timeout):
            await client.command_device("ocpp", 5, command)
        call = session.request.await_args
        assert call.args[:2] == ("POST", f"{BASE}/api/v1/devices/ocpp/5/command/{command}")
        assert call.kwargs["json"] == {}


# ---------------------------------------------------------------------------- coordinator


class TestCoordinator:
    def _make(self, mock_client):
        hass = MagicMock()
        with patch("homeassistant.helpers.frame.report_usage", return_value=None):
            return SinumCoordinator(hass, mock_client, scan_interval=30)

    async def test_chargers_are_stored_with_their_parent_model(self, mock_client):
        mock_client.get_ocpp_devices = AsyncMock(return_value=[_charger()])
        mock_client.get_parent_devices = AsyncMock(
            return_value=[_charge_point(model="Wallbox X")]
        )
        coordinator = self._make(mock_client)
        data = await coordinator._async_update_data()
        assert coordinator.ocpp_devices[5]["connector_status"] == "charging"
        assert coordinator.ocpp_devices[5]["_parent_model"] == "Wallbox X"
        assert data["ocpp"] is coordinator.ocpp_devices

    async def test_firmware_without_ocpp_leaves_the_store_empty(self, mock_client):
        mock_client.get_ocpp_devices = AsyncMock(side_effect=SinumNotSupportedError("404"))
        coordinator = self._make(mock_client)
        await coordinator._async_update_data()
        assert coordinator.ocpp_devices == {}

    async def test_charger_that_disappears_is_reported_as_removed(self, mock_client):
        mock_client.get_ocpp_devices = AsyncMock(return_value=[_charger()])
        coordinator = self._make(mock_client)
        await coordinator._async_update_data()
        mock_client.get_ocpp_devices = AsyncMock(return_value=[{"id": 6, "type": "car_charger"}])
        await coordinator._async_update_data()
        assert coordinator.removed_ids["ocpp"] == frozenset({5})


# ---------------------------------------------------------------------------- helpers


class TestHelpers:
    def test_only_car_chargers_are_listed(self):
        coordinator = _coordinator()
        coordinator.ocpp_devices[7] = {"id": 7, "type": "something_else"}
        coordinator.ocpp_devices[8] = {"id": 8}  # no type: a charger on older docs
        assert [i for i, _ in car_chargers(coordinator)] == [5, 8]

    def test_charge_point_is_found_by_parent_id(self):
        coordinator = _coordinator()
        assert charge_point(coordinator, coordinator.ocpp_devices[5])["id"] == 40

    @pytest.mark.parametrize("device", [{"id": 5}, {"id": 5, "parent_id": 99}])
    def test_charge_point_missing(self, device):
        assert charge_point(_coordinator(), device) is None

    def test_device_info_names_the_charger_and_links_the_charge_point(self):
        charger = _charger(_parent_class="ocpp_parent_device", _parent_id=40, _parent_model="Wallbox X")
        info = ocpp_device_info(_coordinator(charger), 5, "e")
        assert info["identifiers"] == {("sinum", "e_ocpp_5")}
        assert info["name"] == "Garage charger"
        assert info["model"] == "Wallbox X"
        assert info["serial_number"] == "CP-001"
        assert info["sw_version"] == "1.2.3"
        assert info["via_device"] == ("sinum", "e_parent_ocpp_parent_device_40")

    def test_device_info_defaults(self):
        info = ocpp_device_info(_coordinator({"id": 5, "type": "car_charger"}), 5, "e")
        assert info["name"] == "Charger 5"
        assert info["model"] == "Sinum OCPP Car Charger"
        assert info["via_device"] is None

    async def test_command_method_is_bound_to_the_ocpp_bus(self):
        coordinator = _coordinator()
        await ocpp_command_method(coordinator)(5, "stop_charge", None)
        coordinator.client.command_device.assert_awaited_once_with("ocpp", 5, "stop_charge", None)


# ---------------------------------------------------------------------------- sensors


class TestSensors:
    def _sensors(self, charger=None):
        coordinator = _coordinator(charger)
        return {s.entity_description.key: s for s in map(_wire, build_ocpp_sensor_entities(coordinator, "e"))}

    def test_three_phase_charger_gets_every_sensor(self):
        assert len(self._sensors()) == len(OCPP_SENSORS) == 6 + 9

    def test_single_phase_charger_has_no_second_and_third_phase(self):
        charger = _charger()
        del charger["phase_2"], charger["phase_3"]
        keys = set(self._sensors(charger))
        assert "phase_1_power" in keys
        assert not {k for k in keys if k.startswith(("phase_2", "phase_3"))}

    @pytest.mark.parametrize(
        ("key", "expected"),
        [
            ("charge_power", 11040.0),  # mW -> W
            ("phase_1_power", 3680.0),
            ("phase_2_voltage", 231.0),  # mV -> V
            ("phase_3_current", 16.0),  # mA -> A
            ("temperature", 35.2),  # 0.1 degC
            ("soc", 64),
            ("energy_charged_total", 120500),  # Wh
            ("energy_charged_today", 11000),
            ("connector_status", "charging"),
        ],
    )
    def test_values_use_the_documented_units(self, key, expected):
        assert self._sensors()[key].native_value == expected

    def test_a_status_this_version_does_not_know_is_unknown_not_an_error(self):
        sensors = self._sensors(_charger(connector_status="some_new_status"))
        assert sensors["connector_status"].native_value is None

    def test_missing_value_is_unknown(self):
        assert self._sensors(_charger(soc=None))["soc"].native_value is None

    def test_enum_status_lists_every_connector_state(self):
        description = next(d for d in OCPP_SENSORS if d.key == "connector_status")
        assert description.device_class is SensorDeviceClass.ENUM
        assert "suspended_ev" in description.options

    def test_only_the_first_phase_is_enabled_by_default(self):
        enabled = {d.key: d.entity_registry_enabled_default for d in OCPP_SENSORS}
        assert enabled["phase_1_power"] is True
        assert enabled["phase_2_power"] is False and enabled["phase_3_current"] is False

    def test_unique_ids_are_per_charger_and_field(self):
        sensors = self._sensors()
        assert sensors["charge_power"].unique_id == "e_ocpp_5_charge_power"

    def test_unavailable_when_the_charger_disappears(self):
        sensor = self._sensors()["soc"]
        sensor.coordinator.ocpp_devices.clear()
        assert sensor.available is False
        assert sensor.native_value is None


# ---------------------------------------------------------------------------- binary sensors


class TestBinarySensors:
    def _binary(self, status):
        coordinator = _coordinator(_charger(connector_status=status))
        return {
            b.entity_description.key: _wire(b) for b in build_ocpp_binary_sensors(coordinator, "e")
        }

    @pytest.mark.parametrize(
        ("status", "charging", "connected", "problem"),
        [
            ("available", False, False, False),
            ("preparing", False, True, False),
            ("charging", True, True, False),
            ("suspended_evse", False, True, False),
            ("suspended_ev", False, True, False),
            ("finishing", False, True, False),
            ("reserved", False, False, False),
            ("unavailable", False, False, False),
            ("faulted", False, False, True),
        ],
    )
    def test_states_per_connector_status(self, status, charging, connected, problem):
        sensors = self._binary(status)
        assert sensors["charging"].is_on is charging
        assert sensors["vehicle_connected"].is_on is connected
        assert sensors["problem"].is_on is problem

    def test_unknown_when_the_charger_reports_no_status(self):
        coordinator = _coordinator(_charger(connector_status=None))
        sensors = build_ocpp_binary_sensors(coordinator, "e")
        assert len(sensors) == len(OCPP_BINARY_SENSORS)
        assert all(s.is_on is None for s in sensors)

    def test_class_and_ids(self):
        sensor = self._binary("charging")["charging"]
        assert isinstance(sensor, SinumOcppBinarySensor)
        assert sensor.unique_id == "e_ocpp_5_charging"


# ---------------------------------------------------------------------------- switches


class TestChargingSwitch:
    def _switch(self, **extra):
        coordinator = _coordinator(_charger(**extra))
        return _wire(SinumOcppChargingSwitch(coordinator, 5, "e")), coordinator

    @pytest.mark.parametrize(
        ("status", "expected"),
        [("charging", True), ("available", False), ("suspended_ev", False), (None, None)],
    )
    def test_is_on_follows_the_connector_status(self, status, expected):
        switch, _ = self._switch(connector_status=status)
        assert switch.is_on is expected

    async def test_turn_on_starts_the_charge(self):
        switch, coordinator = self._switch()
        await switch.async_turn_on()
        coordinator.client.command_device.assert_awaited_once_with("ocpp", 5, "start_charge", None)
        switch.async_write_ha_state.assert_called_once()

    async def test_turn_off_stops_the_charge(self):
        switch, coordinator = self._switch()
        await switch.async_turn_off()
        coordinator.client.command_device.assert_awaited_once_with("ocpp", 5, "stop_charge", None)

    async def test_the_hub_answer_updates_the_stored_charger(self):
        switch, coordinator = self._switch(connector_status="available")
        coordinator.client.command_device.return_value = {"connector_status": "charging"}
        await switch.async_turn_on()
        assert switch.is_on is True

    @pytest.mark.parametrize("method", ["async_turn_on", "async_turn_off"])
    async def test_hub_error_is_a_homeassistant_error(self, method):
        switch, coordinator = self._switch()
        coordinator.client.command_device.side_effect = Exception("charger offline")
        with pytest.raises(HomeAssistantError, match="charger offline"):
            await getattr(switch, method)()

    async def test_charger_removed_while_commanding_does_not_crash(self):
        switch, coordinator = self._switch()
        coordinator.ocpp_devices.clear()
        await switch.async_turn_on()
        switch.async_write_ha_state.assert_called_once()


class TestAutoChargeSwitch:
    def _switch(self, point=None):
        coordinator = _coordinator(point=point)
        return _wire(SinumOcppAutoChargeSwitch(coordinator, 5, "e")), coordinator

    def test_is_on_reads_the_charge_point(self):
        assert self._switch(_charge_point(auto_charge=True))[0].is_on is True
        assert self._switch(_charge_point(auto_charge=False))[0].is_on is False

    async def test_turn_on_patches_the_charge_point_and_stores_the_answer(self):
        switch, coordinator = self._switch()
        await switch.async_turn_on()
        coordinator.client.patch_ocpp_parent.assert_awaited_once_with(40, {"auto_charge": True})
        assert coordinator.parent_devices[0]["auto_charge"] is True
        assert switch.is_on is True

    async def test_turn_off(self):
        switch, coordinator = self._switch(_charge_point(auto_charge=True))
        coordinator.client.patch_ocpp_parent.return_value = {"auto_charge": False}
        await switch.async_turn_off()
        coordinator.client.patch_ocpp_parent.assert_awaited_once_with(40, {"auto_charge": False})
        assert switch.is_on is False

    async def test_hub_error_is_a_homeassistant_error(self):
        switch, coordinator = self._switch()
        coordinator.client.patch_ocpp_parent.side_effect = Exception("rejected")
        with pytest.raises(HomeAssistantError, match="Cannot enable auto charge: rejected"):
            await switch.async_turn_on()

    async def test_unavailable_without_a_charge_point(self):
        switch, coordinator = self._switch()
        coordinator.parent_devices.clear()
        assert switch.available is False
        assert switch.is_on is None
        with pytest.raises(HomeAssistantError, match="charge point not found"):
            await switch.async_turn_off()
        coordinator.client.patch_ocpp_parent.assert_not_awaited()


class TestChargePointLookup:
    """/parent-devices lists every bus; ids are only unique within one class."""

    def test_a_parent_of_another_class_with_the_same_id_is_not_the_charge_point(self):
        coordinator = _coordinator()
        other = {"id": 40, "class": "alarm_system_parent", "name": "Alarm"}
        coordinator.parent_devices = [other, _charge_point()]
        assert charge_point(coordinator, coordinator.ocpp_devices[5])["class"] == "ocpp_parent_device"

    def test_auto_charge_switch_is_built_next_to_parents_of_other_buses(self):
        coordinator = _coordinator()
        coordinator.parent_devices = [{"id": 40, "class": "wtp_parent_device"}, _charge_point()]
        switches = build_ocpp_switches(coordinator, "e")
        assert [type(s) for s in switches] == [SinumOcppChargingSwitch, SinumOcppAutoChargeSwitch]
        assert switches[1].is_on is False

    def test_no_charge_point_among_other_parents(self):
        coordinator = _coordinator()
        coordinator.parent_devices = [{"id": 40, "class": "wtp_parent_device"}]
        assert charge_point(coordinator, coordinator.ocpp_devices[5]) is None


class TestBuildSwitches:
    def test_charging_and_auto_charge_per_charger(self):
        switches = build_ocpp_switches(_coordinator(), "e")
        assert [type(s) for s in switches] == [SinumOcppChargingSwitch, SinumOcppAutoChargeSwitch]
        assert [s.unique_id for s in switches] == ["e_ocpp_5_charging", "e_ocpp_5_auto_charge"]

    @pytest.mark.parametrize("point", [{"id": 40}, {"id": 99, "auto_charge": True}])
    def test_no_auto_charge_switch_without_the_setting(self, point):
        switches = build_ocpp_switches(_coordinator(point=point), "e")
        assert [type(s) for s in switches] == [SinumOcppChargingSwitch]

    def test_nothing_without_chargers(self):
        coordinator = _coordinator()
        coordinator.ocpp_devices.clear()
        assert build_ocpp_switches(coordinator, "e") == []
        assert build_ocpp_sensor_entities(coordinator, "e") == []
        assert build_ocpp_binary_sensors(coordinator, "e") == []


class TestSensorEntityBasics:
    def test_class(self):
        sensor = build_ocpp_sensor_entities(_coordinator(), "e")[0]
        assert isinstance(sensor, SinumOcppSensor)
        assert sensor.has_entity_name is True
