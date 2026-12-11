"""Binary sensor entities for OCPP car chargers (bus ``ocpp``, Sinum API 1.26)."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from homeassistant.components.binary_sensor import (
    BinarySensorDeviceClass,
    BinarySensorEntity,
    BinarySensorEntityDescription,
)
from homeassistant.const import EntityCategory
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from ._entity_helpers import SinumDeviceAvailableMixin
from ._ocpp_helpers import car_chargers, ocpp_device_info
from .const import (
    OCPP_STATUS_CHARGING,
    OCPP_STATUS_FAULTED,
    OCPP_VEHICLE_CONNECTED_STATUSES,
)
from .coordinator import SinumCoordinator


@dataclass(frozen=True, kw_only=True)
class SinumOcppBinaryDescription(BinarySensorEntityDescription):
    """On while the connector status is one of ``statuses``."""

    statuses: frozenset[str]


OCPP_BINARY_SENSORS: tuple[SinumOcppBinaryDescription, ...] = (
    SinumOcppBinaryDescription(
        key="charging",
        statuses=frozenset({OCPP_STATUS_CHARGING}),
        device_class=BinarySensorDeviceClass.BATTERY_CHARGING,
        translation_key="ocpp_charging",
    ),
    SinumOcppBinaryDescription(
        key="vehicle_connected",
        statuses=OCPP_VEHICLE_CONNECTED_STATUSES,
        device_class=BinarySensorDeviceClass.PLUG,
        translation_key="ocpp_vehicle_connected",
    ),
    SinumOcppBinaryDescription(
        key="problem",
        statuses=frozenset({OCPP_STATUS_FAULTED}),
        device_class=BinarySensorDeviceClass.PROBLEM,
        entity_category=EntityCategory.DIAGNOSTIC,
        translation_key="ocpp_problem",
    ),
)


class SinumOcppBinarySensor(
    SinumDeviceAvailableMixin, CoordinatorEntity[SinumCoordinator], BinarySensorEntity
):
    _attr_has_entity_name = True
    entity_description: SinumOcppBinaryDescription

    def __init__(
        self,
        coordinator: SinumCoordinator,
        device_id: int,
        entry_id: str,
        description: SinumOcppBinaryDescription,
    ) -> None:
        super().__init__(coordinator)
        self.entity_description = description
        self._device_id = device_id
        self._attr_unique_id = f"{entry_id}_ocpp_{device_id}_{description.key}"
        self._attr_device_info = ocpp_device_info(coordinator, device_id, entry_id)

    @property
    def _device(self) -> dict[str, Any]:
        return self.coordinator.ocpp_devices.get(self._device_id, {})

    @property
    def is_on(self) -> bool | None:
        status = self._device.get("connector_status")
        if status is None:
            return None
        return status in self.entity_description.statuses


def build_ocpp_binary_sensors(
    coordinator: SinumCoordinator, entry_id: str
) -> list[SinumOcppBinarySensor]:
    return [
        SinumOcppBinarySensor(coordinator, device_id, entry_id, description)
        for device_id, _device in car_chargers(coordinator)
        for description in OCPP_BINARY_SENSORS
    ]
