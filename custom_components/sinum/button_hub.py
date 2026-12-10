"""Hub restart button (disabled by default: a restart interrupts heating control)."""

from __future__ import annotations

from homeassistant.components.button import ButtonDeviceClass, ButtonEntity
from homeassistant.const import EntityCategory

from ._hub_commands import reboot_hub
from .coordinator import SinumCoordinator
from .sensor_hub import _hub_device_info


class SinumHubRebootButton(ButtonEntity):
    """Restarts the hub through POST /system/reboot."""

    _attr_has_entity_name = True
    _attr_translation_key = "hub_reboot"
    _attr_device_class = ButtonDeviceClass.RESTART
    _attr_entity_category = EntityCategory.CONFIG
    _attr_entity_registry_enabled_default = False

    def __init__(self, coordinator: SinumCoordinator, entry_id: str) -> None:
        self._coordinator = coordinator
        self._attr_unique_id = f"{entry_id}_hub_reboot"
        self._attr_device_info = _hub_device_info(entry_id, coordinator.hub_info)

    async def async_press(self) -> None:
        await reboot_hub(self._coordinator.client)
