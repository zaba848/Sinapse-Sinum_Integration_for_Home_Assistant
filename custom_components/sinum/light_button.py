"""Colour lights of a WTP / SBUS device: the widget colour and the two backlight colours."""

from __future__ import annotations

from typing import Any

from homeassistant.components.light import ATTR_HS_COLOR, ColorMode, LightEntity
from homeassistant.const import EntityCategory
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.restore_state import RestoreEntity
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from ._bus_registry import bus_patch_method
from ._bus_registry import bus_store as _shared_bus_store
from ._entity_helpers import SinumDeviceAvailableMixin, via_device_for
from ._light_helpers import _hex_to_hs, _hs_to_hex, _label, _restore_button_light_state
from .const import DOMAIN, MANUFACTURER
from .coordinator import SinumCoordinator


def _bus_store(coordinator: SinumCoordinator, bus: str) -> dict[int, dict[str, Any]]:
    store = _shared_bus_store(coordinator, bus)
    return coordinator.sbus_devices if store is None else store


WIDGET_COLOR_KEY = "color"
_DEFAULT_COLOR = "#0072c3"
_TRANSLATION_KEYS = {
    WIDGET_COLOR_KEY: "widget_color",
    "backlight_idle_color": "backlight_idle_color",
    "backlight_active_color": "backlight_active_color",
}


def _is_dark(color: str | None) -> bool:
    return not color or color.lstrip("#").lower() in ("000000", "")


class SinumButtonLight(
    SinumDeviceAvailableMixin, CoordinatorEntity[SinumCoordinator], LightEntity, RestoreEntity
):
    """A colour property of a WTP / SBUS device, shown as a light (black means off).

    ``color`` is the widget colour in the Sinum app, not an LED. The real backlight LEDs are
    ``backlight_idle_color`` (device idle) and ``backlight_active_color`` (device active).
    """

    _attr_has_entity_name = True
    _attr_icon = "mdi:led-on"
    _attr_color_mode = ColorMode.HS
    _attr_supported_color_modes = {ColorMode.HS}
    _attr_entity_category = EntityCategory.CONFIG

    def __init__(
        self,
        coordinator: SinumCoordinator,
        device_id: int,
        entry_id: str,
        bus: str,
        color_key: str = WIDGET_COLOR_KEY,
    ) -> None:
        super().__init__(coordinator)
        self._device_id = device_id
        self._bus = bus
        self._color_key = color_key
        self._attr_translation_key = _TRANSLATION_KEYS[color_key]
        # The widget colour keeps the unique id it always had ("..._backlight"), so existing entities stay.
        suffix = "backlight" if color_key == WIDGET_COLOR_KEY else color_key
        self._attr_unique_id = f"{entry_id}_{bus}_{device_id}_{suffix}"
        device = _bus_store(coordinator, bus).get(device_id, {})
        label = _label(device)
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, f"{entry_id}_{bus}_{device_id}")},
            name=label,
            manufacturer=MANUFACTURER,
            model=device.get("_parent_model") or "Sinum Button",
            suggested_area=device.get("_area") or None,
            via_device=via_device_for(device, entry_id),
        )
        self._last_color: str | None = None

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        if self._device:
            return
        await _restore_button_light_state(self)

    @property
    def _device(self) -> dict[str, Any]:
        return _bus_store(self.coordinator, self._bus).get(self._device_id, {})

    @property
    def is_on(self) -> bool:
        d = self._device
        if d:
            return not _is_dark(d.get(self._color_key))
        return bool(self._attr_is_on)

    @property
    def hs_color(self) -> tuple[float, float] | None:
        color = self._device.get(self._color_key)
        if color:
            return _hex_to_hs(color)
        return self._attr_hs_color

    def _store(self) -> dict[int, dict[str, Any]]:
        return _bus_store(self.coordinator, self._bus)

    def _resolve_turn_on_color(self, kwargs: dict[str, Any]) -> str:
        if ATTR_HS_COLOR in kwargs:
            h, s = kwargs[ATTR_HS_COLOR]
            return _hs_to_hex(h, s)
        current = self._device.get(self._color_key)
        if _is_dark(current):
            return self._last_color or _DEFAULT_COLOR
        return str(current)

    async def _patch_bus_color(self, color: str) -> dict[str, Any]:
        patch_method = bus_patch_method(self.coordinator, self._bus)
        if patch_method is None:
            raise HomeAssistantError(f"Unsupported bus for colour patch: {self._bus}")
        try:
            result = await patch_method(self._device_id, {self._color_key: color})
            return result or {}
        except Exception as err:
            raise HomeAssistantError(f"Cannot set {self._color_key}: {err}") from err

    async def async_turn_on(self, **kwargs: Any) -> None:
        color = self._resolve_turn_on_color(kwargs)
        updated = await self._patch_bus_color(color)
        self._store()[self._device_id].update({self._color_key: color, **updated})
        self.async_write_ha_state()

    async def async_turn_off(self, **kwargs: Any) -> None:
        current = self._device.get(self._color_key)
        updated = await self._patch_bus_color("#000000")
        if not _is_dark(current):
            self._last_color = current
        self._store()[self._device_id].update({self._color_key: "#000000", **updated})
        self.async_write_ha_state()
