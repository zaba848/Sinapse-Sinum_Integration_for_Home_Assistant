from __future__ import annotations

from typing import Any

from homeassistant.components.sensor import SensorDeviceClass, SensorEntity, SensorStateClass
from homeassistant.const import (
    PERCENTAGE,
    EntityCategory,
    UnitOfTemperature,
)
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from ._entity_helpers import hub_prefixed_name
from .const import DOMAIN, MANUFACTURER
from .coordinator import SinumCoordinator
from .sensor_bus import SinumSensorDescription

# ── Virtual thermostat sensors ─────────────────────────────────────────────────

VIRTUAL_SENSORS: tuple[SinumSensorDescription, ...] = (
    SinumSensorDescription(
        key="temperature",
        api_key="temperature",
        source="virtual",
        device_class=SensorDeviceClass.TEMPERATURE,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=UnitOfTemperature.CELSIUS,
        scale=0.1,
        suggested_display_precision=1,
        zero_is_unavailable=True,
    ),
    SinumSensorDescription(
        key="humidity",
        api_key="humidity",
        source="virtual",
        device_class=SensorDeviceClass.HUMIDITY,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=PERCENTAGE,
        scale=0.1,
        suggested_display_precision=0,
        zero_is_unavailable=True,
    ),
    SinumSensorDescription(
        key="room_temperature",
        api_key="room_temperature",
        source="virtual",
        device_class=SensorDeviceClass.TEMPERATURE,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=UnitOfTemperature.CELSIUS,
        scale=0.1,
        suggested_display_precision=1,
        translation_key="room_temperature",
    ),
    SinumSensorDescription(
        key="dew_point",
        api_key="dew_point",
        source="virtual",
        device_class=SensorDeviceClass.TEMPERATURE,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=UnitOfTemperature.CELSIUS,
        scale=0.1,
        suggested_display_precision=1,
        translation_key="dew_point",
    ),
)

# ── Extended API diagnostics ───────────────────────────────────────────────────

_OUTPUT_GROUP_KEYS = (
    "outputs",
    "devices",
    "associated_devices",
    "associations",
    "output_ids",
    "device_ids",
    "groups",
)


def _has_nested_collection(items: dict[str, Any]) -> bool:
    return any(isinstance(item, (dict, list, tuple, set)) for item in items.values())


def _count_dict_items(value: dict[str, Any]) -> int:
    if not value:
        return 0
    if not _has_nested_collection(value):
        return len(value)
    return sum(_count_items(item) for item in value.values())


def _count_items(value: Any) -> int:
    if value is None:
        return 0
    if isinstance(value, dict):
        return _count_dict_items(value)
    if isinstance(value, (list, tuple, set)):
        return len(value)
    return 1


class SinumThermostatOutputGroupSensor(CoordinatorEntity[SinumCoordinator], SensorEntity):
    """Diagnostic count for thermostat output groups."""

    _attr_has_entity_name = True
    _attr_translation_key = "thermostat_output_group"
    _attr_entity_category = EntityCategory.DIAGNOSTIC
    _attr_entity_registry_enabled_default = False
    _attr_icon = "mdi:home-thermometer-outline"
    _attr_state_class = SensorStateClass.MEASUREMENT

    def __init__(
        self,
        coordinator: SinumCoordinator,
        device_id: int,
        entry_id: str,
    ) -> None:
        super().__init__(coordinator)
        self._device_id = device_id
        self._entry_id = entry_id
        self._attr_unique_id = f"{entry_id}_virtual_{device_id}_output_group"
        device = coordinator.virtual_devices.get(device_id, {})
        label = device.get("_device_name") or device.get("name", str(device_id))
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, f"{entry_id}_virtual_{device_id}")},
            name=hub_prefixed_name(coordinator, label),
            manufacturer=MANUFACTURER,
            model="Sinum Virtual Device",
        )

    @property
    def _device(self) -> dict[str, Any]:
        return self.coordinator.virtual_devices.get(self._device_id, {})

    @property
    def native_value(self) -> int:
        for key in _OUTPUT_GROUP_KEYS:
            if key in self._device:
                return _count_items(self._device.get(key))
        return 0

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        attrs: dict[str, Any] = {
            "device_id": self._device_id,
            "output_count": self.native_value,
        }
        for key in ("name", "room_id", "state", "enabled", "mode", "class", "source"):
            if key in self._device:
                attrs[key] = self._device[key]
        return attrs
