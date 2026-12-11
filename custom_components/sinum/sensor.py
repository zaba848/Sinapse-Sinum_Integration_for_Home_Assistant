from __future__ import annotations

import logging
from dataclasses import replace

from homeassistant.components.sensor import SensorEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from . import SinumConfigEntry
from ._bus_registry import CDM_BUS
from ._sensor_optional import _add_optional_sensors  # noqa: F401
from .const import (
    STYPE_BUTTON,
    STYPE_TEMPERATURE_REGULATOR,
    VTYPE_THERMOSTAT_OUTPUT_GROUP,
    WTYPE_BUTTON,
    WTYPE_TEMPERATURE_REGULATOR,
)
from .coordinator import SinumCoordinator
from .sensor_automation import SinumAutomationStatusSensor
from .sensor_bridge import build_bridge_sensors
from .sensor_bus import (
    _SENTINEL_INT16,
    LORA_SENSORS,
    SBUS_REGULATOR_SENSORS,
    SBUS_SENSORS,
    WTP_SENSORS,
    SinumButtonSensor,
    SinumSensor,
    SinumSensorDescription,
    SinumTemperatureRegulatorSensor,
)
from .sensor_cdm_descriptions import CDM_TYPE_SENSORS
from .sensor_energy_center import (
    ENERGY_SENSORS,
    SinumEnergyCenterFlowSensor,  # noqa: F401
    SinumEnergyCenterStatusSensor,
    SinumEnergySensor,
)
from .sensor_hub import SinumHubFirmwareSensor, SinumHubUptimeSensor, SinumHubWifiSensor
from .sensor_modbus import build_modbus_sensor_entities, build_slink_sensor_entities
from .sensor_ocpp import build_ocpp_sensor_entities
from .sensor_schedule import (
    SinumScheduleActivePeriodSensor,
    SinumScheduleAssociationCountSensor,
    SinumScheduleFallbackTempSensor,
    SinumScheduleSensor,
    SinumScheduleTargetTempSensor,
)
from .sensor_video import build_video_sensors
from .sensor_virtual import VIRTUAL_SENSORS, SinumThermostatOutputGroupSensor
from .sensor_weather import WEATHER_SENSORS, SinumWeatherSensor

PARALLEL_UPDATES = 0

_LOGGER = logging.getLogger(__name__)


def _add_virtual_sensors(
    coordinator: SinumCoordinator,
    entities: list[SensorEntity],
    entry_id: str,
) -> None:
    for device_id, device in coordinator.virtual_devices.items():
        if device.get("type") == VTYPE_THERMOSTAT_OUTPUT_GROUP:
            entities.append(SinumThermostatOutputGroupSensor(coordinator, device_id, entry_id))
        _append_sinum_sensors(coordinator, entities, entry_id, device_id, device, VIRTUAL_SENSORS)


_WTP_REGULATOR_SENSORS = tuple(d for d in WTP_SENSORS if d.source == "wtp_regulator")
_WTP_NORMAL_SENSORS = tuple(d for d in WTP_SENSORS if d.source == "wtp")
# Custom device module devices have the WTP property names; they read from their own store.
_CDM_REGULATOR_SENSORS = tuple(replace(d, source=CDM_BUS) for d in _WTP_REGULATOR_SENSORS)
_CDM_NORMAL_SENSORS = tuple(replace(d, source=CDM_BUS) for d in _WTP_NORMAL_SENSORS)
# A module script exposes ``battery: 0`` on an air conditioner, which is mains powered.
_CDM_MAINS_TYPES = frozenset({"air_conditioner"})
_CDM_NORMAL_SENSORS_MAINS = tuple(d for d in _CDM_NORMAL_SENSORS if d.key != "battery")


def _append_sinum_sensors(
    coordinator: SinumCoordinator,
    entities: list[SensorEntity],
    entry_id: str,
    device_id: int,
    device: dict,
    descriptions,
) -> None:
    for desc in descriptions:
        if desc.api_key not in device:
            continue
        entities.append(SinumSensor(coordinator, device_id, desc, entry_id))


def _append_regulator_sensors(
    coordinator: SinumCoordinator,
    entities: list[SensorEntity],
    entry_id: str,
    device_id: int,
    device: dict,
    descriptions,
) -> None:
    for desc in descriptions:
        if desc.api_key not in device:
            continue
        entities.append(SinumTemperatureRegulatorSensor(coordinator, device_id, desc, entry_id))


def _add_wtp_sensors(
    coordinator: SinumCoordinator,
    entities: list[SensorEntity],
    entry_id: str,
) -> None:
    for device_id, device in coordinator.wtp_devices.items():
        if device.get("type") == WTYPE_TEMPERATURE_REGULATOR:
            _append_regulator_sensors(
                coordinator,
                entities,
                entry_id,
                device_id,
                device,
                _WTP_REGULATOR_SENSORS,
            )
        _append_sinum_sensors(
            coordinator,
            entities,
            entry_id,
            device_id,
            device,
            _WTP_NORMAL_SENSORS,
        )
        if device.get("type") == WTYPE_BUTTON:
            entities.append(SinumButtonSensor(coordinator, device_id, entry_id, "wtp"))


def _cdm_descriptions(device: dict) -> tuple:
    """Generic WTP-style descriptions plus the ones of the device's own type."""
    device_type = device.get("type", "")
    generic = _CDM_NORMAL_SENSORS_MAINS if device_type in _CDM_MAINS_TYPES else _CDM_NORMAL_SENSORS
    return generic + CDM_TYPE_SENSORS.get(device_type, ())


def _add_cdm_sensors(
    coordinator: SinumCoordinator,
    entities: list[SensorEntity],
    entry_id: str,
) -> None:
    for device_id, device in coordinator.cdm_devices.items():
        if device.get("type") == WTYPE_TEMPERATURE_REGULATOR:
            _append_regulator_sensors(
                coordinator, entities, entry_id, device_id, device, _CDM_REGULATOR_SENSORS
            )
            continue
        _append_sinum_sensors(
            coordinator, entities, entry_id, device_id, device, _cdm_descriptions(device)
        )
        if device.get("type") == WTYPE_BUTTON:
            entities.append(SinumButtonSensor(coordinator, device_id, entry_id, CDM_BUS))


def _add_sbus_sensors(
    coordinator: SinumCoordinator,
    entities: list[SensorEntity],
    entry_id: str,
) -> None:
    for device_id, device in coordinator.sbus_devices.items():
        if device.get("type") == STYPE_TEMPERATURE_REGULATOR:
            _append_regulator_sensors(
                coordinator,
                entities,
                entry_id,
                device_id,
                device,
                SBUS_REGULATOR_SENSORS,
            )
            continue
        _append_sinum_sensors(coordinator, entities, entry_id, device_id, device, SBUS_SENSORS)
        if device.get("type") == STYPE_BUTTON:
            entities.append(SinumButtonSensor(coordinator, device_id, entry_id, "sbus"))


def _add_lora_sensors(
    coordinator: SinumCoordinator,
    entities: list[SensorEntity],
    entry_id: str,
) -> None:
    for device_id, device in coordinator.lora_devices.items():
        for desc in LORA_SENSORS:
            if desc.api_key in device:
                entities.append(SinumSensor(coordinator, device_id, desc, entry_id))


def _add_schedule_sensors(
    coordinator: SinumCoordinator,
    entities: list[SensorEntity],
    entry_id: str,
) -> None:
    for schedule in coordinator.schedules:
        if schedule.get("id") is None:
            continue
        if schedule.get("type") == "thermal":
            entities.append(SinumScheduleTargetTempSensor(coordinator, schedule, entry_id))
            entities.append(SinumScheduleFallbackTempSensor(coordinator, schedule, entry_id))
        entities.append(SinumScheduleActivePeriodSensor(coordinator, schedule, entry_id))
        entities.append(SinumScheduleAssociationCountSensor(coordinator, schedule, entry_id))


def _add_automation_sensors(
    coordinator: SinumCoordinator,
    entities: list[SensorEntity],
    entry_id: str,
) -> None:
    for automation in coordinator.automations:
        if automation.get("id") is not None:
            entities.append(SinumAutomationStatusSensor(coordinator, automation, entry_id))


async def async_setup_entry(
    hass: HomeAssistant,
    entry: SinumConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    coordinator: SinumCoordinator = entry.runtime_data
    entities: list[SensorEntity] = []

    _add_virtual_sensors(coordinator, entities, entry.entry_id)
    _add_wtp_sensors(coordinator, entities, entry.entry_id)
    _add_sbus_sensors(coordinator, entities, entry.entry_id)
    _add_cdm_sensors(coordinator, entities, entry.entry_id)
    _add_lora_sensors(coordinator, entities, entry.entry_id)
    entities.extend(build_modbus_sensor_entities(coordinator, entry.entry_id))
    entities.extend(build_slink_sensor_entities(coordinator, entry.entry_id))
    entities.extend(build_ocpp_sensor_entities(coordinator, entry.entry_id))
    entities.extend(build_video_sensors(coordinator, entry.entry_id))
    entities.extend(build_bridge_sensors(coordinator, entry.entry_id))
    await _add_optional_sensors(coordinator, entities, entry.entry_id)
    _add_schedule_sensors(coordinator, entities, entry.entry_id)
    _add_automation_sensors(coordinator, entities, entry.entry_id)

    async_add_entities(entities)


__all__ = [
    "ENERGY_SENSORS",
    "LORA_SENSORS",
    "SBUS_REGULATOR_SENSORS",
    "SBUS_SENSORS",
    "VIRTUAL_SENSORS",
    "WEATHER_SENSORS",
    "WTP_SENSORS",
    "SinumAutomationStatusSensor",
    "SinumButtonSensor",
    "SinumEnergyCenterStatusSensor",
    "SinumEnergySensor",
    "SinumHubFirmwareSensor",
    "SinumHubUptimeSensor",
    "SinumHubWifiSensor",
    "SinumScheduleActivePeriodSensor",
    "SinumScheduleAssociationCountSensor",
    "SinumScheduleFallbackTempSensor",
    "SinumScheduleSensor",
    "SinumScheduleTargetTempSensor",
    "SinumSensor",
    "SinumSensorDescription",
    "SinumTemperatureRegulatorSensor",
    "SinumThermostatOutputGroupSensor",
    "SinumWeatherSensor",
    "_SENTINEL_INT16",
    "async_setup_entry",
]
