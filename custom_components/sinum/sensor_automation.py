"""Automation status sensors (``/api/v1/automations``): diagnostic, disabled by default."""

from __future__ import annotations

from typing import Any

from homeassistant.components.sensor import SensorEntity
from homeassistant.const import EntityCategory
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN, MANUFACTURER
from .coordinator import SinumCoordinator


class SinumAutomationStatusSensor(CoordinatorEntity[SinumCoordinator], SensorEntity):
    """Read-only automation status from the Sinum automation API."""

    _attr_has_entity_name = True
    _attr_translation_key = "automation_status"
    _attr_entity_category = EntityCategory.DIAGNOSTIC
    _attr_entity_registry_enabled_default = False
    _attr_icon = "mdi:script-text-outline"

    def __init__(
        self,
        coordinator: SinumCoordinator,
        automation: dict[str, Any],
        entry_id: str,
    ) -> None:
        super().__init__(coordinator)
        self._initial_automation = automation
        self._automation_id = automation.get("id")
        self._attr_unique_id = f"{entry_id}_automation_{self._automation_id}_status"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, f"{entry_id}_automations")},
            name="Sinum Automations",
            manufacturer=MANUFACTURER,
            model="Sinum Automation API",
        )

    @property
    def _automation(self) -> dict[str, Any]:
        for automation in getattr(self.coordinator, "automations", []):
            if str(automation.get("id")) == str(self._automation_id):
                return automation
        return self._initial_automation

    def _enabled_state(self) -> str | None:
        for key in ("enabled", "is_enabled", "active"):
            value = self._automation.get(key)
            if isinstance(value, bool):
                return "enabled" if value else "disabled"
        return None

    @property
    def native_value(self) -> str:
        enabled = self._enabled_state()
        if enabled is not None:
            return enabled
        state = self._automation.get("state") or self._automation.get("status")
        return str(state) if state is not None else "unknown"

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        attrs: dict[str, Any] = {"automation_id": self._automation_id}
        for key in ("name", "directory_id", "folder_id", "tags"):
            if key in self._automation:
                attrs[key] = self._automation[key]
        return attrs
