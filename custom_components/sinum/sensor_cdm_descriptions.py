"""Sensor descriptions of the custom device module types that the WTP descriptions do not cover.

Units are the ones the API documents for the module schemas: power in mW, energy in Wh, volumes and
flows in 0.01 m³ and 0.01 m³/h, temperatures in 0.1 °C. ``active_power`` and ``energy_consumed_total``
of a heat meter are already read by the common WTP descriptions, so they are not repeated here.
"""

from __future__ import annotations

from homeassistant.components.sensor import SensorDeviceClass, SensorStateClass
from homeassistant.const import (
    PERCENTAGE,
    UnitOfEnergy,
    UnitOfPower,
    UnitOfTemperature,
    UnitOfVolume,
    UnitOfVolumeFlowRate,
)

from ._bus_registry import CDM_BUS
from .sensor_bus_descriptions import SinumSensorDescription


def _power(key: str) -> SinumSensorDescription:
    return SinumSensorDescription(
        key=key,
        api_key=key,
        source=CDM_BUS,
        device_class=SensorDeviceClass.POWER,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=UnitOfPower.WATT,
        scale=0.001,
        suggested_display_precision=1,
    )


def _energy(key: str, state_class: SensorStateClass) -> SinumSensorDescription:
    return SinumSensorDescription(
        key=key,
        api_key=key,
        source=CDM_BUS,
        device_class=SensorDeviceClass.ENERGY,
        state_class=state_class,
        native_unit_of_measurement=UnitOfEnergy.WATT_HOUR,
        suggested_display_precision=0,
    )


def _temperature(key: str) -> SinumSensorDescription:
    return SinumSensorDescription(
        key=key,
        api_key=key,
        source=CDM_BUS,
        device_class=SensorDeviceClass.TEMPERATURE,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=UnitOfTemperature.CELSIUS,
        scale=0.1,
        suggested_display_precision=1,
    )


def _volume(key: str, device_class: SensorDeviceClass) -> SinumSensorDescription:
    return SinumSensorDescription(
        key=key,
        api_key=key,
        source=CDM_BUS,
        device_class=device_class,
        state_class=SensorStateClass.TOTAL_INCREASING,
        native_unit_of_measurement=UnitOfVolume.CUBIC_METERS,
        scale=0.01,
        suggested_display_precision=2,
    )


def _flow(key: str, device_class: SensorDeviceClass) -> SinumSensorDescription:
    return SinumSensorDescription(
        key=key,
        api_key=key,
        source=CDM_BUS,
        device_class=device_class,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=UnitOfVolumeFlowRate.CUBIC_METERS_PER_HOUR,
        scale=0.01,
        suggested_display_precision=2,
    )


_TEXT_THERMAL_DEMAND = SinumSensorDescription(
    key="thermal_demand",
    api_key="thermal_demand",
    source=CDM_BUS,
    device_class=SensorDeviceClass.ENUM,
    options=["none", "heat", "cool"],
    is_text=True,
    translation_key="thermal_demand",
)

_WATER_FLOW = _flow("current_water_flow", SensorDeviceClass.VOLUME_FLOW_RATE)
_WATER_VOLUME = _volume("total_water_volume", SensorDeviceClass.WATER)

CDM_TYPE_SENSORS: dict[str, tuple[SinumSensorDescription, ...]] = {
    "energy_meter": (
        _power("total_active_power"),
        _energy("energy_sum_total", SensorStateClass.TOTAL_INCREASING),
    ),
    "battery": (
        SinumSensorDescription(
            key="soc",
            api_key="soc",
            source=CDM_BUS,
            device_class=SensorDeviceClass.BATTERY,
            state_class=SensorStateClass.MEASUREMENT,
            native_unit_of_measurement=PERCENTAGE,
            suggested_display_precision=0,
        ),
        _power("charge_power"),
        _energy("energy_charged_today", SensorStateClass.TOTAL_INCREASING),
        _energy("energy_discharged_today", SensorStateClass.TOTAL_INCREASING),
    ),
    "inverter": (
        _power("pv_total_active_power"),
        _power("power_to_grid"),
        _energy("energy_produced_total", SensorStateClass.TOTAL_INCREASING),
    ),
    "car_charger": (
        _power("charge_power"),
        _energy("energy_charged_total", SensorStateClass.TOTAL_INCREASING),
    ),
    # The unit comes from the device itself (``unit``), as for the SBUS analog input.
    "analog_input": (
        SinumSensorDescription(
            key="analog_value",
            api_key="value",
            source=CDM_BUS,
            state_class=SensorStateClass.MEASUREMENT,
            icon="mdi:gauge",
        ),
    ),
    "water_meter": (_WATER_FLOW, _WATER_VOLUME),
    "gas_meter": (
        _flow("current_gas_flow", SensorDeviceClass.VOLUME_FLOW_RATE),
        _volume("gas_consumed_total", SensorDeviceClass.GAS),
    ),
    "heat_meter": (
        _WATER_FLOW,
        _WATER_VOLUME,
        _temperature("flow_temperature"),
        _temperature("return_temperature"),
    ),
    "heat_pump": (
        _TEXT_THERMAL_DEMAND,
        _temperature("current_temperature"),
        _temperature("target_temperature"),
        _temperature("target_temperature_indoor"),
    ),
    "common_dhw_main": (
        _temperature("current_temperature"),
        _temperature("target_temperature"),
    ),
}
