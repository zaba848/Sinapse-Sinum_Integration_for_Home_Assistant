from __future__ import annotations

from homeassistant.components.binary_sensor import BinarySensorEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from . import SinumConfigEntry
from .binary_sensor_bus import _add_bus_binary_sensors, _add_cdm_flag_sensors
from .binary_sensor_ocpp import build_ocpp_binary_sensors
from .binary_sensor_parent import (  # noqa: F401
    SinumParentErrorSensor,
    SinumParentOnlineSensor,
    _add_parent_binary_sensors,
)
from .binary_sensor_video import build_video_binary_sensors
from .coordinator import SinumCoordinator

PARALLEL_UPDATES = 0


async def async_setup_entry(
    hass: HomeAssistant,
    entry: SinumConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    coordinator: SinumCoordinator = entry.runtime_data
    entities: list[BinarySensorEntity] = []
    _add_bus_binary_sensors(coordinator, entities, entry.entry_id)
    _add_cdm_flag_sensors(coordinator, entities, entry.entry_id)
    _add_parent_binary_sensors(coordinator, entities, entry.entry_id)
    entities.extend(build_ocpp_binary_sensors(coordinator, entry.entry_id))
    entities.extend(build_video_binary_sensors(coordinator, entry.entry_id))
    async_add_entities(entities)
