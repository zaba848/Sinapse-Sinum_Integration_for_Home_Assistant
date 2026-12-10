"""Event entity of the Home Assistant bridge: events the hub's own scripts send to Home Assistant."""

from __future__ import annotations

from homeassistant.components.event import EventEntity
from homeassistant.core import callback

from ._bridge_entity import bridge_device_info
from ._bridge_model import parse_bridge_event
from .const import BRIDGE_ELEMENT_EVENT, BRIDGE_EVENT_TYPE
from .coordinator import SinumCoordinator


class SinumBridgeEvent(EventEntity):
    """Fires ``hub_event`` when a hub script calls ``virtual[<bridge>]:call("event", ...)``."""

    _attr_has_entity_name = True
    _attr_translation_key = "bridge_event"
    _attr_icon = "mdi:message-flash"
    _attr_event_types = [BRIDGE_EVENT_TYPE]

    def __init__(self, coordinator: SinumCoordinator, entry_id: str) -> None:
        self._coordinator = coordinator
        self._attr_unique_id = f"{entry_id}_bridge_event"
        self._attr_device_info = bridge_device_info(coordinator, entry_id)

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        self.async_on_remove(self._coordinator.add_bridge_listener(self._on_element))

    @callback
    def _on_element(self, name: str, value: str) -> None:
        data = parse_bridge_event(value) if name == BRIDGE_ELEMENT_EVENT else None
        if data is None:
            return
        self._trigger_event(BRIDGE_EVENT_TYPE, data)
        self.async_write_ha_state()


def build_bridge_events(coordinator: SinumCoordinator, entry_id: str) -> list[EventEntity]:
    if coordinator.bridge_device_id is None:
        return []
    return [SinumBridgeEvent(coordinator, entry_id)]
