"""Entities of custom device module devices: the WTP-style types.

The devices are shaped like the ones read from the lab boards (API 1.26.0): the WTP property names,
no room, no parent, a ``custom_device_id`` and a ``uuid``.
"""

from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from homeassistant.exceptions import HomeAssistantError

from custom_components.sinum import binary_sensor, climate, cover, light, number, sensor, switch
from custom_components.sinum.binary_sensor_bus import SinumBinarySensor
from custom_components.sinum.climate_bus import SinumTemperatureRegulatorClimate
from custom_components.sinum.cover_cdm import SinumCdmBlindCover
from custom_components.sinum.light_dimmer_bus import SinumBusDimmerLight
from custom_components.sinum.light_rgb import SinumBusRgbLight
from custom_components.sinum.number_bus import SinumAnalogOutputNumber
from custom_components.sinum.sensor_bus import SinumSensor, SinumTemperatureRegulatorSensor
from custom_components.sinum.switch_bus import SinumBusRelaySwitch

CDM = "custom_device_module"


def _device(device_id, type_, **extra):
    return {
        "id": device_id,
        "type": type_,
        "name": f"{type_} {device_id}",
        "status": "online",
        "room_id": None,
        "parent_id": None,
        "custom_device_id": 55,
        "uuid": f"{type_}-module",
        **extra,
    }


def _coordinator(*devices):
    c = MagicMock()
    c.cdm_devices = {d["id"]: d for d in devices}
    c.wtp_devices = {}
    c.sbus_devices = {}
    c.lora_devices = {}
    c.virtual_devices = {}
    c.slink_devices = {}
    c.modbus_devices = {}
    c.ocpp_devices = {}
    c.video_devices = {}
    c.parent_devices = []
    c.schedules = []
    c.automations = []
    c.variables = []
    c.hub_name = ""
    c.client.patch_cdm_device = AsyncMock(return_value={})
    c.client.command_device = AsyncMock(return_value={})
    c.client.get_variables = AsyncMock(return_value=[])
    return c


def _entry(coordinator):
    entry = MagicMock()
    entry.runtime_data = coordinator
    entry.entry_id = "entry"
    return entry


async def _setup(platform, coordinator):
    added: list = []
    with patch("custom_components.sinum.sensor._add_optional_sensors", AsyncMock()):
        await platform.async_setup_entry(MagicMock(), _entry(coordinator), added.extend)
    return added


def _wire(entity):
    entity.hass = MagicMock()
    entity.async_write_ha_state = MagicMock()
    return entity


class TestRelaySwitch:
    async def test_relay_becomes_a_switch(self):
        c = _coordinator(_device(64, "relay", state=False))
        entities = [e for e in await _setup(switch, c) if isinstance(e, SinumBusRelaySwitch)]
        assert [e.unique_id for e in entities] == ["entry_custom_device_module_64"]
        assert entities[0].device_info["model"] == "Sinum Custom Device Module Relay"

    async def test_other_types_are_not_switches(self):
        c = _coordinator(_device(65, "temperature_sensor", temperature=215))
        assert [e for e in await _setup(switch, c) if isinstance(e, SinumBusRelaySwitch)] == []

    @pytest.mark.parametrize("turn_on", [True, False])
    async def test_switching_patches_the_module(self, turn_on):
        c = _coordinator(_device(64, "relay", state=not turn_on))
        c.client.patch_cdm_device.return_value = {"state": turn_on}
        entity = _wire(SinumBusRelaySwitch(c, 64, "entry", CDM))
        await (entity.async_turn_on() if turn_on else entity.async_turn_off())
        c.client.patch_cdm_device.assert_awaited_once_with(64, {"state": turn_on})
        assert entity.is_on is turn_on


class TestLights:
    async def test_dimmer_and_rgb_controller(self):
        c = _coordinator(
            _device(70, "dimmer", state=True, target_level=40),
            _device(71, "rgb_controller", state=True, brightness=50, led_color="#ff0000"),
        )
        added = await _setup(light, c)
        assert sorted(e.unique_id for e in added) == [
            "entry_custom_device_module_70",
            "entry_custom_device_module_71",
        ]
        assert {type(e) for e in added} == {SinumBusDimmerLight, SinumBusRgbLight}

    async def test_rgb_controller_commands_go_to_the_module(self):
        c = _coordinator(_device(71, "rgb_controller", state=False, available_color_modes=["rgb"]))
        entity = _wire(SinumBusRgbLight(c, 71, "entry", CDM))
        await entity.async_turn_on()
        assert c.client.command_device.await_args.args[:3] == (CDM, 71, "turn_on")

    async def test_dimmer_turn_on_patches_the_module(self):
        c = _coordinator(_device(70, "dimmer", state=False, target_level=0))
        entity = _wire(SinumBusDimmerLight(c, 70, "entry", CDM))
        await entity.async_turn_on()
        assert c.client.patch_cdm_device.await_args.args[0] == 70

    def test_models_name_the_bus(self):
        c = _coordinator(_device(71, "rgb_controller", state=True))
        entity = SinumBusRgbLight(c, 71, "entry", CDM)
        assert entity.device_info["model"] == "Sinum Custom Device Module RGB Controller"


class TestBinarySensors:
    @pytest.mark.parametrize(
        ("type_", "extra", "expected"),
        [
            ("two_state_input_sensor", {"state": True}, True),
            ("motion_sensor", {"motion_detected": True}, True),
            ("motion_sensor", {"motion_detected": False}, False),
            ("flood_sensor", {"flood_detected": False}, False),
            ("smoke_sensor", {"smoke_detected": True}, True),
            ("opening_sensor", {"open": True}, True),
            ("opening_sensor", {"open": False}, False),
        ],
    )
    async def test_sensor_types(self, type_, extra, expected):
        c = _coordinator(_device(80, type_, **extra))
        entities = [e for e in await _setup(binary_sensor, c) if isinstance(e, SinumBinarySensor)]
        assert len(entities) == 1
        assert entities[0].unique_id.startswith("entry_custom_device_module_80_")
        assert entities[0].is_on is expected

    async def test_regulator_reports_target_reached(self):
        c = _coordinator(
            _device(81, "temperature_regulator", target_temperature_reached=True, system_mode="off")
        )
        entities = [e for e in await _setup(binary_sensor, c) if isinstance(e, SinumBinarySensor)]
        assert [e.unique_id for e in entities] == ["entry_custom_device_module_81_target_reached"]
        assert entities[0].is_on is True

    async def test_a_fan_coil_valve_is_not_a_cdm_type(self):
        c = _coordinator(_device(82, "fan_coil", valve_state=True))
        assert [e for e in await _setup(binary_sensor, c) if isinstance(e, SinumBinarySensor)] == []


class TestSensors:
    async def test_measurements(self):
        c = _coordinator(
            _device(90, "temperature_sensor", temperature=215),
            _device(91, "humidity_sensor", humidity=480),
            _device(92, "light_sensor", illuminance=120),
            _device(93, "co2_sensor", co2=640),
            _device(94, "pressure_sensor", pressure=10132),
        )
        entities = [e for e in await _setup(sensor, c) if isinstance(e, SinumSensor)]
        by_id = {e.unique_id: e for e in entities}
        assert by_id["entry_custom_device_module_90_temperature"].native_value == pytest.approx(
            21.5
        )
        assert by_id["entry_custom_device_module_91_humidity"].native_value == pytest.approx(48.0)
        assert by_id["entry_custom_device_module_92_illuminance"].native_value == 120
        assert by_id["entry_custom_device_module_93_co2"].native_value == 640
        assert by_id["entry_custom_device_module_94_pressure"].native_value == pytest.approx(1013.2)

    async def test_device_info_names_the_module(self):
        c = _coordinator(_device(90, "temperature_sensor", temperature=215))
        entity = next(e for e in await _setup(sensor, c) if isinstance(e, SinumSensor))
        assert entity.device_info["model"] == "Sinum Custom Device Module Device"
        assert entity.device_info["identifiers"] == {("sinum", "entry_custom_device_module_90")}

    async def test_regulator_sensors_replace_the_plain_ones(self):
        c = _coordinator(
            _device(95, "temperature_regulator", temperature=205, target_temperature=215)
        )
        entities = [e for e in await _setup(sensor, c) if isinstance(e, SinumSensor)]
        assert {type(e) for e in entities} == {SinumTemperatureRegulatorSensor}
        assert len(entities) == 2

    async def test_button_sensor(self):
        c = _coordinator(_device(96, "button", press_type="short"))
        added = await _setup(sensor, c)
        assert any(e.unique_id.startswith("entry_custom_device_module_96") for e in added)


class TestAnalogOutput:
    async def test_number_entity(self):
        c = _coordinator(
            _device(100, "analog_output", value=500, value_minimum=0, value_maximum=1000, unit="mV")
        )
        entities = [e for e in await _setup(number, c) if isinstance(e, SinumAnalogOutputNumber)]
        assert [e.unique_id for e in entities] == ["entry_custom_device_module_100"]
        assert entities[0].native_value == 500
        assert entities[0].native_max_value == 1000

    async def test_set_value_patches_the_module(self):
        c = _coordinator(_device(100, "analog_output", value=500))
        c.client.patch_cdm_device.return_value = {"value": 700}
        entity = _wire(SinumAnalogOutputNumber(c, 100, "entry", CDM))
        await entity.async_set_native_value(700.0)
        c.client.patch_cdm_device.assert_awaited_once_with(100, {"value": 700})
        assert entity.native_value == 700

    async def test_patch_failure_is_reported(self):
        c = _coordinator(_device(100, "analog_output", value=500))
        c.client.patch_cdm_device.side_effect = RuntimeError("boom")
        entity = _wire(SinumAnalogOutputNumber(c, 100, "entry", CDM))
        with pytest.raises(HomeAssistantError, match="Cannot set analog output: boom"):
            await entity.async_set_native_value(1.0)

    async def test_unsupported_bus_is_reported(self, monkeypatch):
        c = _coordinator(_device(100, "analog_output", value=500))
        entity = _wire(SinumAnalogOutputNumber(c, 100, "entry", CDM))
        monkeypatch.setattr("custom_components.sinum.number_bus.bus_patch_method", lambda *_: None)
        with pytest.raises(HomeAssistantError, match="unsupported bus"):
            await entity.async_set_native_value(1.0)

    def test_sbus_numbers_keep_their_unique_id(self):
        c = _coordinator()
        c.sbus_devices = {9: _device(9, "analog_output", value=1)}
        c.client.patch_sbus_device = AsyncMock(return_value={})
        entity = SinumAnalogOutputNumber(c, 9, "entry")
        assert entity.unique_id == "entry_sbus_9"
        assert entity.device_info["model"] == "Sinum SBUS Analog Output"


class TestBlindCover:
    def _blind(self, **extra):
        return _device(
            105,
            "blind_controller",
            current_opening=40,
            current_tilt=10,
            target_opening=40,
            target_tilt=10,
            labels=["percent_opening_control", "percent_tilt_control"],
            **extra,
        )

    async def test_blind_controller_becomes_a_cover(self):
        c = _coordinator(self._blind())
        covers = [e for e in await _setup(cover, c) if isinstance(e, SinumCdmBlindCover)]
        assert [e.unique_id for e in covers] == ["entry_custom_device_module_105"]
        assert covers[0].current_cover_position == 40
        assert covers[0].current_cover_tilt_position == 10
        assert covers[0].device_info["model"] == "Sinum Custom Device Module Blind Controller"

    async def test_other_types_are_not_covers(self):
        c = _coordinator(_device(106, "relay", state=False))
        assert [e for e in await _setup(cover, c) if isinstance(e, SinumCdmBlindCover)] == []

    async def test_commands_go_to_the_module(self):
        c = _coordinator(self._blind())
        c.client.command_device.return_value = {"target_opening": 100}
        entity = _wire(SinumCdmBlindCover(c, 105, "entry"))
        await entity.async_open_cover()
        assert c.client.command_device.await_args.args[:3] == (CDM, 105, "up")
        await entity.async_set_cover_position(position=60)
        assert c.client.command_device.await_args.args == (CDM, 105, "open", {"open": 60})


class TestRegulatorClimate:
    async def test_regulator_becomes_a_climate_entity(self):
        c = _coordinator(
            _device(
                110,
                "temperature_regulator",
                target_temperature=215,
                system_mode="heating",
                mode_mutable=True,
                target_temperature_minimum=50,
                target_temperature_maximum=350,
            )
        )
        entities = [
            e for e in await _setup(climate, c) if isinstance(e, SinumTemperatureRegulatorClimate)
        ]
        assert [e.unique_id for e in entities] == ["entry_custom_device_module_regulator_110"]
        assert entities[0].target_temperature == 21.5
        assert entities[0].min_temp == 5.0

    async def test_target_temperature_patches_the_module(self):
        c = _coordinator(
            _device(110, "temperature_regulator", target_temperature=215, system_mode="heating")
        )
        c.client.patch_cdm_device.return_value = {"target_temperature": 220}
        entity = _wire(SinumTemperatureRegulatorClimate(c, 110, "entry", CDM))
        await entity.async_set_temperature(temperature=22.0)
        assert c.client.patch_cdm_device.await_args.args[0] == 110
