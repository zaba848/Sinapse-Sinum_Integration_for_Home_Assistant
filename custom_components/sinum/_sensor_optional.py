"""Optional/hub sensor factory functions for async_setup_entry."""

from __future__ import annotations

import logging
from typing import Any

from homeassistant.components.sensor import SensorEntity

from ._polled_endpoints import Getter, SinumPolledEndpoints, probe_endpoints
from .coordinator import SinumCoordinator
from .sensor_bus_descriptions import SinumSensorDescription
from .sensor_energy_center import (
    ENERGY_SENSORS,
    STORAGE_SENSORS,
    SinumEnergyCenterDataSensor,
    SinumEnergyCenterFlowSensor,
    SinumEnergyCenterStatusSensor,
    SinumEnergySensor,
    SinumEnergyStorageSensor,
    SinumEnergyStorageStatusSensor,
)
from .sensor_hub import SinumHubFirmwareSensor, SinumHubUptimeSensor, SinumHubWifiSensor
from .sensor_weather import WEATHER_SENSORS, SinumWeatherSensor

_LOGGER = logging.getLogger(__name__)


def _polled_getters(client: Any) -> dict[str, Getter]:
    return {
        "weather": client.get_weather,
        "energy": client.get_energy,
        "flow_monitor": client.get_energy_center_flow_monitor,
        "consumption": client.get_energy_center_consumption,
        "production": client.get_energy_center_production,
        "storage": client.get_energy_center_storage,
    }


async def _polled_endpoints(coordinator: SinumCoordinator) -> SinumPolledEndpoints:
    """Read each endpoint once; sensors are made only for the ones this hub answered."""
    getters = _polled_getters(coordinator.client)
    answers = await probe_endpoints(getters)
    return SinumPolledEndpoints(coordinator.hass, coordinator.config_entry, getters, answers)


def _described_sensors(
    polled: SinumPolledEndpoints,
    endpoint: str,
    descriptions: tuple[SinumSensorDescription, ...],
    sensor_class: type[SinumWeatherSensor | SinumEnergySensor],
    entry_id: str,
) -> list[SensorEntity]:
    answer = polled.data.get(endpoint, {})
    return [sensor_class(polled, d, entry_id) for d in descriptions if d.api_key in answer]


async def _try_add_energy_center_sensor(
    coordinator: SinumCoordinator, entities: list[SensorEntity], entry_id: str
) -> None:
    try:
        ec = await coordinator.client.get_energy_center_summary()
        entities.append(SinumEnergyCenterStatusSensor(coordinator.client, ec, entry_id))
    except Exception:
        _LOGGER.debug("Energy Center endpoints not available on this hub")


_ENERGY_CENTER_DATA_SENSORS = (
    (
        "consumption",
        "energy_center_data_consumption",
        "mdi:lightning-bolt",
        ("total", "total_consumption"),
    ),
    ("production", "energy_center_data_production", "mdi:solar-power", ("total", "all")),
)


def _energy_center_detail_sensors(
    polled: SinumPolledEndpoints, entry_id: str
) -> list[SensorEntity]:
    entities: list[SensorEntity] = []
    if "flow_monitor" in polled.data:
        entities.append(SinumEnergyCenterFlowSensor(polled, entry_id))
    entities.extend(
        SinumEnergyCenterDataSensor(polled, entry_id, endpoint, tkey, icon, value_path=path)
        for endpoint, tkey, icon, path in _ENERGY_CENTER_DATA_SENSORS
        if endpoint in polled.data
    )
    return entities


def _energy_storage_sensors(polled: SinumPolledEndpoints, entry_id: str) -> list[SensorEntity]:
    if "storage" not in polled.data:
        return []
    entities: list[SensorEntity] = [
        SinumEnergyStorageSensor(polled, entry_id, suffix, tkey, icon, path, dc, sc, unit)
        for suffix, tkey, icon, path, dc, sc, unit in STORAGE_SENSORS
    ]
    entities.append(SinumEnergyStorageStatusSensor(polled, entry_id))
    return entities


def _add_hub_sensors(
    coordinator: SinumCoordinator, entities: list[SensorEntity], entry_id: str
) -> None:
    if not coordinator.hub_info:
        return
    entities.append(SinumHubUptimeSensor(coordinator, entry_id))
    entities.append(SinumHubFirmwareSensor(coordinator, entry_id))
    wifi = coordinator.hub_info.get("wifi", {})
    if isinstance(wifi, dict) and wifi.get("signal") is not None:
        entities.append(SinumHubWifiSensor(coordinator, entry_id))


async def _add_optional_sensors(
    coordinator: SinumCoordinator,
    entities: list[SensorEntity],
    entry_id: str,
) -> None:
    polled = await _polled_endpoints(coordinator)
    entities.extend(
        _described_sensors(polled, "weather", WEATHER_SENSORS, SinumWeatherSensor, entry_id)
    )
    entities.extend(
        _described_sensors(polled, "energy", ENERGY_SENSORS, SinumEnergySensor, entry_id)
    )
    await _try_add_energy_center_sensor(coordinator, entities, entry_id)
    entities.extend(_energy_center_detail_sensors(polled, entry_id))
    entities.extend(_energy_storage_sensors(polled, entry_id))
    _add_hub_sensors(coordinator, entities, entry_id)
