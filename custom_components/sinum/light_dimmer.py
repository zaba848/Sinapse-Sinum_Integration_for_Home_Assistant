from __future__ import annotations

from typing import Any

from homeassistant.components.light import (
    ATTR_BRIGHTNESS,
    ATTR_COLOR_TEMP_KELVIN,
    ATTR_HS_COLOR,
    ColorMode,
    LightEntity,
)
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.restore_state import RestoreEntity
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from ._bus_registry import virtual_command_method
from ._light_helpers import (
    _color_mode,
    _hs_to_hex,
    _kelvin_to_hex,
    _label,
    _restore_light_state,
    _supported_color_modes,
)
from .const import DOMAIN, MANUFACTURER
from .coordinator import SinumCoordinator, SinumDeviceAvailableMixin
from .light_dimmer_bus import SinumBusDimmerLight  # noqa: F401


class SinumDimmerLight(
    SinumDeviceAvailableMixin, CoordinatorEntity[SinumCoordinator], LightEntity, RestoreEntity
):
    """Dimmer/RGB controller integrator."""

    _attr_has_entity_name = True
    _attr_name = None
    _attr_min_color_temp_kelvin = 1000
    _attr_max_color_temp_kelvin = 6500
    _attr_icon = "mdi:led-strip-variant"

    def __init__(self, coordinator: SinumCoordinator, device_id: int, entry_id: str) -> None:
        super().__init__(coordinator)
        self._device_id = device_id
        self._attr_unique_id = f"{entry_id}_virtual_{device_id}"
        device = coordinator.virtual_devices.get(device_id, {})
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, f"{entry_id}_virtual_{device_id}")},
            name=_label(device),
            manufacturer=MANUFACTURER,
            model=device.get("_parent_model") or "Sinum Dimmer/RGB Controller",
            suggested_area=device.get("_area") or None,
        )

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        if self._device:
            return
        await _restore_light_state(self)

    @property
    def _device(self) -> dict[str, Any]:
        return self.coordinator.virtual_devices.get(self._device_id, {})

    @property
    def supported_color_modes(self) -> set[ColorMode]:
        return _supported_color_modes(self._device)

    @property
    def color_mode(self) -> ColorMode:
        return _color_mode(self._device)

    @property
    def is_on(self) -> bool:
        if self._device:
            return bool(self._device.get("state"))
        return bool(self._attr_is_on)

    @property
    def brightness(self) -> int | None:
        raw = self._device.get("brightness")
        if raw is not None:
            return round(raw / 100 * 255)
        return self._attr_brightness

    @property
    def hs_color(self) -> tuple[float, float] | None:
        from ._light_helpers import _hex_to_hs

        hex_color = self._device.get("led_color")
        if not hex_color:
            return None
        return _hex_to_hs(hex_color)

    @property
    def color_temp_kelvin(self) -> int | None:
        return self._device.get("white_temperature")

    # ``led_color`` and ``white_temperature`` are read-only properties of the integrator: a PATCH
    # is refused ("Parameter is read only"). Colour, temperature and brightness are commands.

    def _color_commands(self, kwargs: dict[str, Any]) -> list[tuple[str, dict[str, Any]]]:
        if ATTR_HS_COLOR in kwargs:
            h, s = kwargs[ATTR_HS_COLOR]
            return [("set_color", {"set_color": [_hs_to_hex(h, s)]})]
        if ATTR_COLOR_TEMP_KELVIN not in kwargs:
            return []
        kelvin = kwargs[ATTR_COLOR_TEMP_KELVIN]
        if self._device.get("led_strip_type", "").lower() == "rgb":
            return [("set_color", {"set_color": [_kelvin_to_hex(kelvin)]})]
        return [("set_temperature", {"set_temperature": [kelvin]})]

    def _turn_on_commands(self, kwargs: dict[str, Any]) -> list[tuple[str, dict[str, Any] | None]]:
        commands: list[tuple[str, dict[str, Any] | None]] = (
            [] if self.is_on else [("turn_on", None)]
        )
        commands += self._color_commands(kwargs)
        if ATTR_BRIGHTNESS in kwargs:
            level = max(1, round(kwargs[ATTR_BRIGHTNESS] / 255 * 100))
            commands.append(("set_brightness", {"set_brightness": [level]}))
        return commands or [("turn_on", None)]

    async def _send(self, commands: list[tuple[str, dict[str, Any] | None]], err_msg: str) -> None:
        send = virtual_command_method(self.coordinator)
        try:
            for command, body in commands:
                updated = await send(self._device_id, command, body)
                device = self.coordinator.virtual_devices.get(self._device_id)
                if device is not None:
                    device.update(updated)
        except Exception as err:
            raise HomeAssistantError(f"{err_msg}: {err}") from err
        self.async_write_ha_state()

    async def async_turn_on(self, **kwargs: Any) -> None:
        await self._send(self._turn_on_commands(kwargs), "Cannot turn on")

    async def async_turn_off(self, **kwargs: Any) -> None:
        await self._send([("turn_off", None)], "Cannot turn off")
