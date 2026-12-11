"""Entities of the custom device module types that the WTP descriptions do not cover.

The property names and units are the ones read from the lab boards (API 1.26.0): power in mW,
energy in Wh, volumes in 0.01 m³ and temperatures in 0.1 °C.
"""

from __future__ import annotations

from unittest.mock import MagicMock, patch

import pytest
from homeassistant.components.climate import ClimateEntityFeature, HVACMode
from homeassistant.exceptions import HomeAssistantError

from custom_components.sinum import binary_sensor, climate, event, number, sensor, switch
from custom_components.sinum.binary_sensor_bus import SinumBinarySensor
from custom_components.sinum.climate_air_conditioner import SinumAirConditionerClimate
from custom_components.sinum.event import SinumButtonEvent
from custom_components.sinum.number_bus import SinumRadiatorOpeningNumber
from custom_components.sinum.sensor_bus import SinumSensor
from custom_components.sinum.switch_bus import SinumCommonValveSwitch
from tests.test_custom_device_module_entities import _coordinator, _device, _setup, _wire

CDM = "custom_device_module"


async def _sensors(*devices):
    added = await _setup(sensor, _coordinator(*devices))
    return {
        e.unique_id.split("custom_device_module_")[1]: e
        for e in added
        if isinstance(e, SinumSensor)
    }


class TestTypeSensors:
    async def test_energy_meter(self):
        by_id = await _sensors(
            _device(10, "energy_meter", total_active_power=1_500_000, energy_sum_total=42_000)
        )
        assert by_id["10_total_active_power"].native_value == pytest.approx(1500.0)
        assert by_id["10_total_active_power"].native_unit_of_measurement == "W"
        assert by_id["10_energy_sum_total"].native_value == 42_000
        assert by_id["10_energy_sum_total"].native_unit_of_measurement == "Wh"

    async def test_battery(self):
        by_id = await _sensors(
            _device(
                11,
                "battery",
                soc=55,
                charge_power=-2_000_000,
                energy_charged_today=800,
                energy_discharged_today=300,
            )
        )
        assert by_id["11_soc"].native_value == 55
        assert by_id["11_soc"].native_unit_of_measurement == "%"
        assert by_id["11_charge_power"].native_value == pytest.approx(-2000.0)
        assert by_id["11_energy_charged_today"].native_value == 800
        assert by_id["11_energy_discharged_today"].native_value == 300

    async def test_inverter_and_car_charger(self):
        by_id = await _sensors(
            _device(
                12,
                "inverter",
                pv_total_active_power=3_000_000,
                power_to_grid=1_000_000,
                energy_produced_total=9000,
            ),
            _device(13, "car_charger", charge_power=7_400_000, energy_charged_total=120),
        )
        assert by_id["12_pv_total_active_power"].native_value == pytest.approx(3000.0)
        assert by_id["12_power_to_grid"].native_value == pytest.approx(1000.0)
        assert by_id["12_energy_produced_total"].native_value == 9000
        assert by_id["13_charge_power"].native_value == pytest.approx(7400.0)
        assert by_id["13_energy_charged_total"].native_value == 120

    async def test_meters(self):
        by_id = await _sensors(
            _device(14, "water_meter", total_water_volume=12345, current_water_flow=250),
            _device(15, "gas_meter", gas_consumed_total=6789, current_gas_flow=40),
            _device(
                16,
                "heat_meter",
                total_water_volume=100,
                flow_temperature=453,
                return_temperature=301,
                energy_consumed_total=5000,
            ),
        )
        assert by_id["14_total_water_volume"].native_value == pytest.approx(123.45)
        assert by_id["14_total_water_volume"].native_unit_of_measurement == "m³"
        assert by_id["14_current_water_flow"].native_value == pytest.approx(2.5)
        assert by_id["15_gas_consumed_total"].native_value == pytest.approx(67.89)
        assert by_id["15_current_gas_flow"].native_value == pytest.approx(0.4)
        assert by_id["16_flow_temperature"].native_value == pytest.approx(45.3)
        assert by_id["16_return_temperature"].native_value == pytest.approx(30.1)
        # The heat meter's energy is read by the common description, not repeated here.
        assert by_id["16_energy_consumed_total"].native_value == 5000

    async def test_heat_pump(self):
        by_id = await _sensors(
            _device(
                17,
                "heat_pump",
                thermal_demand="heat",
                current_temperature=455,
                target_temperature=480,
                target_temperature_indoor=215,
            )
        )
        assert by_id["17_thermal_demand"].native_value == "heat"
        assert by_id["17_thermal_demand"].options == ["none", "heat", "cool"]
        assert by_id["17_current_temperature"].native_value == pytest.approx(45.5)
        assert by_id["17_target_temperature"].native_value == pytest.approx(48.0)
        assert by_id["17_target_temperature_indoor"].native_value == pytest.approx(21.5)

    async def test_domestic_hot_water(self):
        by_id = await _sensors(
            _device(18, "common_dhw_main", current_temperature=512, target_temperature=550)
        )
        assert by_id["18_current_temperature"].native_value == pytest.approx(51.2)
        assert by_id["18_target_temperature"].native_value == pytest.approx(55.0)

    async def test_analog_input_takes_its_unit_from_the_device(self):
        by_id = await _sensors(
            _device(22, "analog_input", value=1250.0, unit="mV", value_valid=True)
        )
        assert by_id["22_analog_value"].native_value == 1250.0
        assert by_id["22_analog_value"].native_unit_of_measurement == "mV"

    async def test_missing_properties_make_no_entity(self):
        by_id = await _sensors(_device(19, "battery", soc=80))
        assert set(by_id) == {"19_soc"}

    async def test_air_conditioner_has_no_battery_sensor(self):
        by_id = await _sensors(_device(20, "air_conditioner", battery=0, target_temperature=210))
        assert "20_battery" not in by_id

    async def test_other_types_keep_their_battery_sensor(self):
        by_id = await _sensors(_device(21, "temperature_sensor", temperature=200, battery=87))
        assert by_id["21_battery"].native_value == 87

    def test_every_translation_key_is_translated(self):
        import json
        from pathlib import Path

        from custom_components.sinum.sensor_cdm_descriptions import CDM_TYPE_SENSORS

        root = Path(sensor.__file__).parent
        keys = {
            d.translation_key
            for descriptions in CDM_TYPE_SENSORS.values()
            for d in descriptions
            if d.translation_key
        }
        for name in ("strings.json", "translations/en.json", "translations/pl.json"):
            names = json.loads((root / name).read_text(encoding="utf-8"))["entity"]["sensor"]
            assert keys <= set(names), (name, keys - set(names))

    async def test_quantities_of_one_device_have_distinct_names(self):
        added = await _setup(
            sensor,
            _coordinator(
                _device(
                    37,
                    "battery",
                    soc=1,
                    charge_power=1,
                    energy_charged_today=1,
                    energy_discharged_today=1,
                ),
                _device(
                    38,
                    "inverter",
                    pv_total_active_power=1,
                    power_to_grid=1,
                    energy_produced_total=1,
                ),
            ),
        )
        for device_id in (37, 38):
            keys = [
                e.entity_description.translation_key
                for e in added
                if f"_{device_id}_" in e.unique_id
            ]
            assert len(keys) == len(set(keys)) and all(keys)

    async def test_unique_ids_of_every_type_are_distinct(self):
        devices = [
            _device(30, "energy_meter", total_active_power=1, energy_sum_total=1),
            _device(31, "battery", soc=1, charge_power=1, energy_charged_today=1),
            _device(32, "inverter", pv_total_active_power=1, power_to_grid=1),
            _device(33, "heat_meter", energy_consumed_total=1, total_water_volume=1),
            _device(34, "heat_pump", thermal_demand="none", target_temperature_indoor=200),
            _device(35, "common_dhw_main", current_temperature=1, target_temperature=1),
            _device(36, "air_conditioner", battery=0, target_temperature=1),
        ]
        added = await _setup(sensor, _coordinator(*devices))
        ids = [e.unique_id for e in added]
        assert len(ids) == len(set(ids))


class TestFlagBinarySensors:
    async def _flags(self, *devices):
        added = await _setup(binary_sensor, _coordinator(*devices))
        return {
            e.unique_id.split("custom_device_module_")[1]: e
            for e in added
            if isinstance(e, SinumBinarySensor)
        }

    async def test_heat_pump_flags(self):
        by_id = await self._flags(
            _device(40, "heat_pump", electric_heater_active=True, enabled=False)
        )
        assert by_id["40_electric_heater_active"].is_on is True
        assert by_id["40_enabled"].is_on is False
        assert by_id["40_enabled"].entity_description.entity_category is not None

    async def test_hot_water_heat_demand(self):
        by_id = await self._flags(_device(41, "common_dhw_main", heat_demand=True))
        assert by_id["41_heat_demand"].is_on is True

    async def test_analog_input_validity(self):
        by_id = await self._flags(_device(42, "analog_input", value=5, value_valid=False))
        assert by_id["42_value_valid"].is_on is False

    async def test_flags_the_device_does_not_report_are_skipped(self):
        by_id = await self._flags(_device(43, "heat_pump", enabled=True))
        assert set(by_id) == {"43_enabled"}

    async def test_types_without_flags_add_nothing(self):
        assert await self._flags(_device(44, "relay", state=True)) == {}


class TestRadiatorOpening:
    def _actuator(self, **extra):
        return _device(
            50, "radiator_actuator", opening=40, opening_minimum=1, opening_maximum=99, **extra
        )

    async def test_actuator_becomes_a_number(self):
        c = _coordinator(self._actuator())
        added = [e for e in await _setup(number, c) if isinstance(e, SinumRadiatorOpeningNumber)]
        assert [e.unique_id for e in added] == ["entry_custom_device_module_50_opening"]
        entity = added[0]
        assert (entity.native_value, entity.native_min_value, entity.native_max_value) == (
            40,
            1,
            99,
        )
        assert entity.native_unit_of_measurement == "%"
        assert entity.device_info["model"] == "Sinum Custom Device Module Radiator Actuator"

    async def test_limits_default_when_the_device_has_none(self):
        c = _coordinator(_device(51, "radiator_actuator", opening=10))
        entity = SinumRadiatorOpeningNumber(c, 51, "entry")
        assert (entity.native_min_value, entity.native_max_value) == (0, 100)

    async def test_actuator_without_opening_is_skipped(self):
        c = _coordinator(_device(52, "radiator_actuator"))
        added = await _setup(number, c)
        assert [e for e in added if isinstance(e, SinumRadiatorOpeningNumber)] == []

    async def test_missing_value_reads_as_unknown(self):
        c = _coordinator(self._actuator())
        entity = SinumRadiatorOpeningNumber(c, 50, "entry")
        del c.cdm_devices[50]["opening"]
        assert entity.native_value is None

    async def test_set_value_patches_the_module(self):
        c = _coordinator(self._actuator())
        c.client.patch_cdm_device.return_value = {"opening": 60}
        entity = _wire(SinumRadiatorOpeningNumber(c, 50, "entry"))
        await entity.async_set_native_value(60.0)
        c.client.patch_cdm_device.assert_awaited_once_with(50, {"opening": 60})
        assert entity.native_value == 60

    async def test_patch_failure_is_reported(self):
        c = _coordinator(self._actuator())
        c.client.patch_cdm_device.side_effect = RuntimeError("boom")
        entity = _wire(SinumRadiatorOpeningNumber(c, 50, "entry"))
        with pytest.raises(HomeAssistantError, match="Cannot set valve opening: boom"):
            await entity.async_set_native_value(60.0)


class TestCommonValve:
    async def test_valve_becomes_a_switch(self):
        c = _coordinator(_device(60, "common_valve", enabled=True, blockade=False))
        added = [e for e in await _setup(switch, c) if isinstance(e, SinumCommonValveSwitch)]
        assert [e.unique_id for e in added] == ["entry_custom_device_module_60"]
        assert added[0].is_on is True
        assert added[0].extra_state_attributes == {"blockade": False}
        assert added[0].device_info["model"] == "Sinum Custom Device Module Common Valve"

    @pytest.mark.parametrize("turn_on", [True, False])
    async def test_switching_patches_the_module(self, turn_on):
        c = _coordinator(_device(60, "common_valve", enabled=not turn_on))
        c.client.patch_cdm_device.return_value = {"enabled": turn_on}
        entity = _wire(SinumCommonValveSwitch(c, 60, "entry", CDM))
        await (entity.async_turn_on() if turn_on else entity.async_turn_off())
        c.client.patch_cdm_device.assert_awaited_once_with(60, {"enabled": turn_on})
        assert entity.is_on is turn_on

    async def test_patch_failure_is_reported(self):
        c = _coordinator(_device(60, "common_valve", enabled=True))
        c.client.patch_cdm_device.side_effect = RuntimeError("boom")
        entity = _wire(SinumCommonValveSwitch(c, 60, "entry", CDM))
        with pytest.raises(HomeAssistantError, match="Cannot close valve: boom"):
            await entity.async_turn_off()

    async def test_unsupported_bus_is_reported(self, monkeypatch):
        c = _coordinator(_device(60, "common_valve", enabled=True))
        entity = _wire(SinumCommonValveSwitch(c, 60, "entry", CDM))
        monkeypatch.setattr("custom_components.sinum.switch_bus.bus_patch_method", lambda *_: None)
        with pytest.raises(HomeAssistantError, match="unsupported bus"):
            await entity.async_turn_on()

    def test_sbus_valve_keeps_its_unique_id(self):
        c = _coordinator()
        c.sbus_devices = {9: _device(9, "common_valve", enabled=True)}
        entity = SinumCommonValveSwitch(c, 9, "entry")
        assert entity.unique_id == "entry_sbus_9"
        assert entity.device_info["model"] == "Sinum SBUS Common Valve"


class TestButtonEvent:
    async def test_button_becomes_an_event_entity(self):
        c = _coordinator(_device(70, "button", action="single_press", buttons_count=1))
        added = await _setup(event, c)
        entities = [e for e in added if isinstance(e, SinumButtonEvent)]
        assert [e.unique_id for e in entities] == ["entry_custom_device_module_70_event"]
        assert entities[0].device_info["model"] == "Sinum Custom Device Module Button"

    async def test_a_new_action_fires_the_event(self):
        c = _coordinator(_device(70, "button", action="single_press", buttons_count=1))
        with patch("homeassistant.helpers.frame.report_usage", return_value=None):
            entity = _wire(SinumButtonEvent(c, 70, "entry", CDM))
        fired = []
        entity._trigger_event = lambda kind, attrs: fired.append((kind, attrs))
        c.cdm_devices[70]["action"] = "double_press"
        entity._handle_coordinator_update()
        assert fired == [("pressed", {"action": "double_press", "buttons_count": 1})]


def _air_conditioner(**extra):
    properties = {
        "state": True,
        "mode": "automatic",
        "fan_speed": "low",
        "target_temperature": 210,
        "room_temperature": 234,
        "target_temperature_minimum": 50,
        "target_temperature_maximum": 350,
        "precision": 10,
        "available_modes": ["automatic", "cooling", "heating"],
        "available_fan_speeds": ["low", "medium", "high"],
        "vertical_swing_available_states": [],
        "horizontal_swing_available_states": [],
    }
    return _device(80, "air_conditioner", **{**properties, **extra})


class TestAirConditioner:
    def _entity(self, **extra):
        c = _coordinator(_air_conditioner(**extra))
        return c, _wire(SinumAirConditionerClimate(c, 80, "entry"))

    async def test_module_becomes_a_climate_entity(self):
        c = _coordinator(_air_conditioner())
        added = await _setup(climate, c)
        entities = [e for e in added if isinstance(e, SinumAirConditionerClimate)]
        assert [e.unique_id for e in entities] == ["entry_custom_device_module_80"]
        assert entities[0].device_info["model"] == "Sinum Custom Device Module Air Conditioner"

    async def test_other_types_are_not_air_conditioners(self):
        c = _coordinator(_device(81, "relay", state=True))
        added = await _setup(climate, c)
        assert [e for e in added if isinstance(e, SinumAirConditionerClimate)] == []

    def test_reads_the_device(self):
        _, entity = self._entity()
        assert entity.hvac_mode == HVACMode.HEAT_COOL
        assert entity.hvac_modes == [
            HVACMode.OFF,
            HVACMode.HEAT_COOL,
            HVACMode.COOL,
            HVACMode.HEAT,
        ]
        assert entity.current_temperature == pytest.approx(23.4)
        assert entity.target_temperature == pytest.approx(21.0)
        assert (entity.min_temp, entity.max_temp) == (5.0, 35.0)
        assert entity.target_temperature_step == 1.0
        assert entity.fan_mode == "low"
        assert entity.fan_modes == ["low", "medium", "high"]
        assert entity.extra_state_attributes == {"mode": "automatic"}

    def test_features_follow_what_the_device_offers(self):
        _, entity = self._entity()
        assert entity.supported_features & ClimateEntityFeature.FAN_MODE
        assert not entity.supported_features & ClimateEntityFeature.SWING_MODE
        assert not entity.supported_features & ClimateEntityFeature.SWING_HORIZONTAL_MODE
        _, swinging = self._entity(
            vertical_swing_available_states=["stopped", "full_swing"],
            horizontal_swing_available_states=["stopped", "fixed_left"],
            vertical_swing_state="stopped",
            horizontal_swing_state="fixed_left",
        )
        assert swinging.supported_features & ClimateEntityFeature.SWING_MODE
        assert swinging.supported_features & ClimateEntityFeature.SWING_HORIZONTAL_MODE
        assert swinging.swing_modes == ["stopped", "full_swing"]
        assert swinging.swing_mode == "stopped"
        assert swinging.swing_horizontal_modes == ["stopped", "fixed_left"]
        assert swinging.swing_horizontal_mode == "fixed_left"

    def test_off_state_and_off_mode_read_as_off(self):
        _, switched_off = self._entity(state=False)
        _, mode_off = self._entity(mode="off")
        assert switched_off.hvac_mode == HVACMode.OFF
        assert mode_off.hvac_mode == HVACMode.OFF

    def test_modes_without_a_counterpart_read_as_unknown(self):
        _, entity = self._entity(mode="eco", available_modes=["automatic", "eco", "ion"])
        assert entity.hvac_mode is None
        assert entity.hvac_modes == [HVACMode.OFF, HVACMode.HEAT_COOL]
        assert entity.extra_state_attributes == {"mode": "eco"}

    async def test_switching_on_and_off_only_touches_the_state(self):
        c, entity = self._entity()
        c.client.patch_cdm_device.return_value = {"state": False}
        await entity.async_turn_off()
        c.client.patch_cdm_device.assert_awaited_with(80, {"state": False})
        assert entity.hvac_mode == HVACMode.OFF
        c.client.patch_cdm_device.return_value = {"state": True}
        await entity.async_turn_on()
        c.client.patch_cdm_device.assert_awaited_with(80, {"state": True})
        assert entity.hvac_mode == HVACMode.HEAT_COOL

    async def test_hvac_mode_off_keeps_the_mode(self):
        c, entity = self._entity()
        await entity.async_set_hvac_mode(HVACMode.OFF)
        c.client.patch_cdm_device.assert_awaited_once_with(80, {"state": False})

    @pytest.mark.parametrize(
        ("hvac_mode", "mode"),
        [
            (HVACMode.COOL, "cooling"),
            (HVACMode.HEAT, "heating"),
            (HVACMode.HEAT_COOL, "automatic"),
            (HVACMode.FAN_ONLY, "fan"),
            (HVACMode.DRY, "drying"),
        ],
    )
    async def test_hvac_mode_turns_the_unit_on_in_that_mode(self, hvac_mode, mode):
        c, entity = self._entity()
        await entity.async_set_hvac_mode(hvac_mode)
        c.client.patch_cdm_device.assert_awaited_once_with(80, {"state": True, "mode": mode})

    async def test_unsupported_hvac_mode_is_refused(self):
        c, entity = self._entity()
        with pytest.raises(HomeAssistantError, match="not supported"):
            await entity.async_set_hvac_mode(HVACMode.AUTO)
        c.client.patch_cdm_device.assert_not_awaited()

    async def test_temperature_goes_to_the_module(self):
        c, entity = self._entity()
        c.client.patch_cdm_device.return_value = {"target_temperature": 225}
        await entity.async_set_temperature(temperature=22.5)
        c.client.patch_cdm_device.assert_awaited_once_with(80, {"target_temperature": 225})

    async def test_fan_speed_goes_to_the_module(self):
        c, entity = self._entity()
        c.client.patch_cdm_device.return_value = {"fan_speed": "high"}
        await entity.async_set_fan_mode("high")
        c.client.patch_cdm_device.assert_awaited_once_with(80, {"fan_speed": "high"})
        assert entity.fan_mode == "high"

    async def test_swing_goes_to_the_module(self):
        c, entity = self._entity(
            vertical_swing_available_states=["stopped", "full_swing"],
            horizontal_swing_available_states=["stopped", "fixed_left"],
        )
        await entity.async_set_swing_mode("full_swing")
        c.client.patch_cdm_device.assert_awaited_with(80, {"vertical_swing_state": "full_swing"})
        await entity.async_set_swing_horizontal_mode("fixed_left")
        c.client.patch_cdm_device.assert_awaited_with(80, {"horizontal_swing_state": "fixed_left"})

    async def test_a_choice_the_device_does_not_offer_is_refused(self):
        c, entity = self._entity()
        with pytest.raises(HomeAssistantError, match="turbo is not offered"):
            await entity.async_set_fan_mode("turbo")
        c.client.patch_cdm_device.assert_not_awaited()

    async def test_patch_failure_is_reported(self):
        c, entity = self._entity()
        c.client.patch_cdm_device.side_effect = RuntimeError("boom")
        with pytest.raises(HomeAssistantError, match="Cannot turn on: boom"):
            await entity.async_turn_on()

    async def test_empty_answer_leaves_the_stored_device_alone(self):
        c, entity = self._entity()
        c.client.patch_cdm_device.return_value = {}
        await entity.async_turn_on()
        assert c.cdm_devices[80]["state"] is True

    def test_missing_device_is_unavailable(self):
        c, entity = self._entity()
        entity.coordinator.last_update_success = True
        c.cdm_devices.clear()
        assert entity.available is False
        assert isinstance(c, MagicMock)
