"""Sensor of the Home Assistant bridge: the outcome of the last command the hub ran."""

from __future__ import annotations

from homeassistant.components.sensor import SensorEntity
from homeassistant.const import EntityCategory
from homeassistant.core import callback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from ._bridge_entity import bridge_device_info, stored_bridge
from ._bridge_model import element_value
from .const import BRIDGE_ELEMENT_STATUS
from .coordinator import SinumCoordinator

_STATE_MAX_LENGTH = 255


class SinumBridgeStatusSensor(CoordinatorEntity[SinumCoordinator], SensorEntity):
    """``#<n> <command> ok|error: <detail>``, written by the bridge after every command."""

    _attr_has_entity_name = True
    _attr_translation_key = "bridge_status"
    _attr_entity_category = EntityCategory.DIAGNOSTIC
    _attr_icon = "mdi:transit-connection-variant"

    def __init__(self, coordinator: SinumCoordinator, entry_id: str) -> None:
        super().__init__(coordinator)
        self._attr_unique_id = f"{entry_id}_bridge_status"
        self._attr_device_info = bridge_device_info(coordinator, entry_id)

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        self.async_on_remove(self.coordinator.add_bridge_listener(self._on_element))

    @callback
    def _on_element(self, name: str, value: str) -> None:
        if name == BRIDGE_ELEMENT_STATUS:
            self.async_write_ha_state()

    @property
    def available(self) -> bool:
        return super().available and stored_bridge(self.coordinator) is not None

    @property
    def native_value(self) -> str | None:
        value = element_value(stored_bridge(self.coordinator), BRIDGE_ELEMENT_STATUS)
        return value[:_STATE_MAX_LENGTH] if value else None


def build_bridge_sensors(coordinator: SinumCoordinator, entry_id: str) -> list[SensorEntity]:
    if coordinator.bridge_device_id is None:
        return []
    return [SinumBridgeStatusSensor(coordinator, entry_id)]
