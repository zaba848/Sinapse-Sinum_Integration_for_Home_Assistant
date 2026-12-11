"""Button-panel backlight settings of WTP and SBUS devices (relays, dimmers, blind controllers).

A device with the ``has_backlight`` label reports ``backlight_mode`` (``auto``, ``fixed`` or ``off``),
``backlight_brightness`` (0 to 100 %), ``backlight_idle_color`` and ``backlight_active_color``; all four are
writable with a PATCH. On a lab board the hub answered HTTP 422 to a brightness change while the mode was
``auto`` ("cannot be modified when backlight_mode is auto"), so brightness is only writable in ``fixed`` mode.

The generic ``color`` property of such a device is the widget colour in the Sinum app, not the LED.
"""

from __future__ import annotations

from collections.abc import Iterator
from typing import Any

from homeassistant.components.number import NumberEntity, NumberMode
from homeassistant.components.select import SelectEntity
from homeassistant.const import PERCENTAGE, EntityCategory
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from ._bus_registry import bus_patch_method
from ._bus_registry import bus_store as _shared_bus_store
from ._entity_helpers import SinumDeviceAvailableMixin, via_device_for
from ._light_helpers import _label, _labels
from .const import DOMAIN, MANUFACTURER
from .coordinator import SinumCoordinator

BACKLIGHT_BUSES = ("wtp", "sbus")
BACKLIGHT_MODES = ["auto", "fixed", "off"]
MODE_KEY = "backlight_mode"
BRIGHTNESS_KEY = "backlight_brightness"
COLOR_KEYS = ("backlight_idle_color", "backlight_active_color")


def bus_store(coordinator: SinumCoordinator, bus: str) -> dict[int, dict[str, Any]]:
    store = _shared_bus_store(coordinator, bus)
    return coordinator.sbus_devices if store is None else store


def has_backlight(device: dict[str, Any]) -> bool:
    return "has_backlight" in _labels(device)


def backlight_devices(coordinator: SinumCoordinator) -> Iterator[tuple[str, int]]:
    """Yield (bus, device id) of every WTP and SBUS device that has a backlight."""
    for bus in BACKLIGHT_BUSES:
        for device_id, device in bus_store(coordinator, bus).items():
            if has_backlight(device):
                yield bus, device_id


class SinumBacklightEntity(SinumDeviceAvailableMixin, CoordinatorEntity[SinumCoordinator]):
    """Shared plumbing: the device's store entry and a PATCH that updates it."""

    _attr_has_entity_name = True
    _attr_entity_category = EntityCategory.CONFIG
    _key: str

    def __init__(
        self, coordinator: SinumCoordinator, device_id: int, entry_id: str, bus: str
    ) -> None:
        super().__init__(coordinator)
        self._device_id = device_id
        self._bus = bus
        self._attr_unique_id = f"{entry_id}_{bus}_{device_id}_{self._key}"
        device = self._device
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, f"{entry_id}_{bus}_{device_id}")},
            name=_label(device),
            manufacturer=MANUFACTURER,
            model=device.get("_parent_model") or "Sinum device",
            suggested_area=device.get("_area") or None,
            via_device=via_device_for(device, entry_id),
        )

    @property
    def _device(self) -> dict[str, Any]:
        return bus_store(self.coordinator, self._bus).get(self._device_id, {})

    async def _patch(self, payload: dict[str, Any], what: str) -> None:
        patch_method = bus_patch_method(self.coordinator, self._bus)
        if patch_method is None:
            raise HomeAssistantError(f"Cannot set {what}: unsupported bus {self._bus}")
        try:
            updated = await patch_method(self._device_id, payload)
        except Exception as err:
            raise HomeAssistantError(f"Cannot set {what}: {err}") from err
        self._device.update({**payload, **(updated or {})})
        self.async_write_ha_state()


class SinumBacklightModeSelect(SinumBacklightEntity, SelectEntity):
    """Backlight mode: automatic (by the ambient light sensor), fixed brightness, or off."""

    _key = MODE_KEY
    _attr_translation_key = "backlight_mode"
    _attr_icon = "mdi:led-strip-variant"
    _attr_options = BACKLIGHT_MODES

    @property
    def current_option(self) -> str | None:
        return self._device.get(MODE_KEY)

    async def async_select_option(self, option: str) -> None:
        await self._patch({MODE_KEY: option}, "backlight mode")


class SinumBacklightBrightness(SinumBacklightEntity, NumberEntity):
    """Backlight brightness in percent; the hub accepts a change only in ``fixed`` mode."""

    _key = BRIGHTNESS_KEY
    _attr_translation_key = "backlight_brightness"
    _attr_icon = "mdi:brightness-percent"
    _attr_mode = NumberMode.SLIDER
    _attr_native_min_value = 0.0
    _attr_native_max_value = 100.0
    _attr_native_step = 1.0
    _attr_native_unit_of_measurement = PERCENTAGE

    @property
    def native_value(self) -> float | None:
        raw = self._device.get(BRIGHTNESS_KEY)
        return float(raw) if raw is not None else None

    async def async_set_native_value(self, value: float) -> None:
        if self._device.get(MODE_KEY) != "fixed":
            raise HomeAssistantError(
                "The backlight brightness can only be changed when the backlight mode is fixed"
            )
        await self._patch({BRIGHTNESS_KEY: int(value)}, "backlight brightness")
