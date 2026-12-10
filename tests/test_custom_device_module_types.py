"""Entities of the custom device module types that the WTP descriptions do not cover.

The property names and units are the ones read from the lab boards (API 1.26.0): power in mW,
energy in Wh, volumes in 0.01 m³ and temperatures in 0.1 °C.
"""

from __future__ import annotations

import pytest

from custom_components.sinum import sensor
from custom_components.sinum.sensor_bus import SinumSensor
from tests.test_custom_device_module_entities import _coordinator, _device, _setup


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

    async def test_missing_properties_make_no_entity(self):
        by_id = await _sensors(_device(19, "battery", soc=80))
        assert set(by_id) == {"19_soc"}

    async def test_air_conditioner_has_no_battery_sensor(self):
        by_id = await _sensors(_device(20, "air_conditioner", battery=0, target_temperature=210))
        assert "20_battery" not in by_id

    async def test_other_types_keep_their_battery_sensor(self):
        by_id = await _sensors(_device(21, "temperature_sensor", temperature=200, battery=87))
        assert by_id["21_battery"].native_value == 87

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
