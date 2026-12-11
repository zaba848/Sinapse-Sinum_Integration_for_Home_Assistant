from __future__ import annotations

from typing import Any

from homeassistant.components.light import EFFECT_OFF, ColorMode, LightEntity, LightEntityFeature
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.restore_state import RestoreEntity
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from ._bus_registry import bus_command_method, bus_label
from ._bus_registry import bus_store as _shared_bus_store
from ._entity_helpers import SinumDeviceAvailableMixin, via_device_for
from ._light_commands import (
    RgbCommand,
    active_animation_label,
    animation_labels,
    rgb_turn_on_commands,
    send_rgb_commands,
)
from ._light_helpers import (
    _color_mode,
    _hex_to_hs,
    _label,
    _restore_light_state,
    _supported_color_modes,
    _supports_color_temperature,
)
from .const import DOMAIN, MANUFACTURER
from .coordinator import SinumCoordinator
from .light_button import SinumButtonLight  # noqa: F401


def _bus_store_rgb(coordinator: SinumCoordinator, bus: str) -> dict[int, dict[str, Any]]:
    store = _shared_bus_store(coordinator, bus)
    return coordinator.sbus_devices if store is None else store


class SinumBusRgbLight(
    SinumDeviceAvailableMixin, CoordinatorEntity[SinumCoordinator], LightEntity, RestoreEntity
):
    """SBUS or WTP rgb_controller.

    ``led_color``, ``white_temperature`` and ``brightness`` are read-only; the generic ``color``
    property only colours the device's widget in the Sinum app (checked on hardware: a PATCH of
    ``color`` left ``led_color`` unchanged). Colour, temperature, brightness and on/off are
    documented commands (``_light_commands``), the same ones the virtual integrator takes.
    """

    _attr_has_entity_name = True
    _attr_name = None
    _attr_min_color_temp_kelvin = 1000
    _attr_max_color_temp_kelvin = 6500
    _attr_icon = "mdi:led-strip-variant"

    def __init__(
        self, coordinator: SinumCoordinator, device_id: int, entry_id: str, bus: str
    ) -> None:
        super().__init__(coordinator)
        self._device_id = device_id
        self._bus = bus
        self._attr_unique_id = f"{entry_id}_{bus}_{device_id}"
        device = _bus_store_rgb(coordinator, bus).get(device_id, {})
        label = _label(device)
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, f"{entry_id}_{bus}_{device_id}")},
            name=label,
            manufacturer=MANUFACTURER,
            model=device.get("_parent_model") or f"Sinum {bus_label(bus)} RGB Controller",
            suggested_area=device.get("_area") or None,
            via_device=via_device_for(device, entry_id),
        )

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        if self._device:
            return
        await _restore_light_state(self)

    @property
    def _device(self) -> dict[str, Any]:
        return _bus_store_rgb(self.coordinator, self._bus).get(self._device_id, {})

    @property
    def is_on(self) -> bool:
        if self._device:
            return bool(self._device.get("state"))
        return bool(self._attr_is_on)

    @property
    def supported_color_modes(self) -> set[ColorMode]:
        if self._bus == "sbus":
            # SBUS rgb_controllers always support HS via Lua, regardless of
            # whether the hub currently reports led_color in the device dict.
            modes = {ColorMode.HS}
            if _supports_color_temperature(self._device):
                modes.add(ColorMode.COLOR_TEMP)
            return modes
        return _supported_color_modes(self._device)

    @property
    def color_mode(self) -> ColorMode:
        if self._bus == "sbus":
            mode = str(self._device.get("color_mode", "")).lower()
            if mode in {"temperature", "color_temp", "white_temperature"}:
                return ColorMode.COLOR_TEMP
            return ColorMode.HS
        return _color_mode(self._device)

    @property
    def brightness(self) -> int | None:
        raw = self._device.get("brightness")
        if raw is not None:
            return round(raw / 100 * 255)
        return self._attr_brightness

    @property
    def hs_color(self) -> tuple[float, float] | None:
        # led_color is the actual hardware output; HS extraction ignores V so dimming
        # doesn't affect the reported hue/saturation shown in the HA colour picker.
        hex_color = self._device.get("led_color") or self._device.get("color")
        if not hex_color:
            return None
        return _hex_to_hs(hex_color)

    @property
    def color_temp_kelvin(self) -> int | None:
        return self._device.get("white_temperature")

    # ------------------------------------------------------------------ effects
    # The controller's user animations (``animations``) are the effects; ``off`` stops the running one.

    @property
    def supported_features(self) -> LightEntityFeature:
        if animation_labels(self._device):
            return LightEntityFeature.EFFECT
        return LightEntityFeature(0)

    @property
    def effect_list(self) -> list[str] | None:
        labels = list(animation_labels(self._device))
        return [*labels, EFFECT_OFF] if labels else None

    @property
    def effect(self) -> str | None:
        if not animation_labels(self._device):
            return None
        return active_animation_label(self._device) or EFFECT_OFF

    # ------------------------------------------------------------------ commands

    async def _send(self, commands: list[RgbCommand], err_msg: str) -> None:
        send = bus_command_method(self.coordinator, self._bus)
        if send is None:
            raise HomeAssistantError(f"{err_msg}: unsupported bus for RGB commands: {self._bus}")
        store = _bus_store_rgb(self.coordinator, self._bus)
        await send_rgb_commands(send, store, self._device_id, commands, err_msg)
        self.async_write_ha_state()

    async def async_turn_on(self, **kwargs: Any) -> None:
        commands = rgb_turn_on_commands(self._device, self.is_on, kwargs)
        await self._send(commands, "Cannot turn on")

    async def async_turn_off(self, **kwargs: Any) -> None:
        await self._send([("turn_off", None)], "Cannot turn off")
