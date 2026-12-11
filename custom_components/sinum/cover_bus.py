"""Shared blind_controller cover entity for bus devices (WTP / SBUS)."""

from __future__ import annotations

from typing import Any

from homeassistant.components.cover import (
    ATTR_POSITION,
    ATTR_TILT_POSITION,
    CoverDeviceClass,
    CoverEntity,
)
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.restore_state import RestoreEntity
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from ._bus_registry import bus_command_method, bus_store
from ._cover_helpers import (
    _allowed_opening,
    _blind_features,
    _compare_target_current,
    _cover_command_and_apply,
    _ensure_blind_configured,
    _label,
    _restore_cover_from_last_state,
)
from ._entity_helpers import SinumDeviceAvailableMixin, via_device_for
from .const import DOMAIN, MANUFACTURER
from .coordinator import SinumCoordinator


class SinumBusBlindCover(
    SinumDeviceAvailableMixin, CoordinatorEntity[SinumCoordinator], CoverEntity, RestoreEntity
):
    """Bus blind_controller — position 0 (closed) – 100 (open), tilt when reported.

    Subclasses set ``_bus`` (bus registry name) and ``_default_model``.
    """

    _attr_has_entity_name = True
    _attr_name = None
    _attr_device_class = CoverDeviceClass.BLIND
    _bus: str
    _default_model: str

    def __init__(self, coordinator: SinumCoordinator, device_id: int, entry_id: str) -> None:
        super().__init__(coordinator)
        self._device_id = device_id
        key = f"{entry_id}_{self._bus}_{device_id}"
        self._attr_unique_id = key
        device = self._device
        self._attr_supported_features = _blind_features(device)
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, key)},
            name=_label(device),
            manufacturer=MANUFACTURER,
            model=device.get("_parent_model") or self._default_model,
            suggested_area=device.get("_area") or None,
            via_device=via_device_for(device, entry_id),
        )

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        if self._device:
            return
        await _restore_cover_from_last_state(self, restore_tilt=True)

    @property
    def _device(self) -> dict[str, Any]:
        store = bus_store(self.coordinator, self._bus) or {}
        return store.get(self._device_id, {})

    def _live_or_restored(self, key: str, restored: int | None) -> int | None:
        if not self._device:
            return restored
        value = self._device.get(key)
        return int(value) if value is not None else None

    @property
    def current_cover_position(self) -> int | None:
        return self._live_or_restored("current_opening", self._attr_current_cover_position)

    @property
    def current_cover_tilt_position(self) -> int | None:
        return self._live_or_restored("current_tilt", self._attr_current_cover_tilt_position)

    @property
    def is_closed(self) -> bool | None:
        pos = self.current_cover_position
        return None if pos is None else pos == 0

    def _movement_delta(self) -> int:
        """Signed (target - current) opening while the blind moves, else 0.

        Firmware 1.26 reports no motion flag for blind controllers (none of 17 WTP and
        5 SBUS payloads carries ``action_in_progress``). The hub sets target = current
        when a move ends or is stopped (verified on an SBUS blind), so a remaining delta
        means movement. An explicit ``action_in_progress: false`` still wins.
        """
        if self._device.get("action_in_progress") is False:
            return 0
        return _compare_target_current(self._device) or 0

    @property
    def is_opening(self) -> bool:
        return self._movement_delta() > 0

    @property
    def is_closing(self) -> bool:
        return self._movement_delta() < 0

    async def _command_and_apply(
        self, command: str, body: dict[str, Any] | None, err_msg: str
    ) -> None:
        send = bus_command_method(self.coordinator, self._bus)
        if send is None:
            raise HomeAssistantError(f"Unsupported bus for cover command: {self._bus}")
        await _cover_command_and_apply(
            self,
            bus_store(self.coordinator, self._bus) or {},
            self._device_id,
            send,
            command,
            body,
            err_msg,
        )

    async def _movement(self, command: str, body: dict[str, Any] | None, err_msg: str) -> None:
        """Send a movement command, refusing it when the hub would silently drop it."""
        device = self._device
        _ensure_blind_configured(device, _label(device))
        await self._command_and_apply(command, body, err_msg)

    async def async_open_cover(self, **kwargs: Any) -> None:
        await self._movement("up", None, "Cannot open cover")

    async def async_close_cover(self, **kwargs: Any) -> None:
        await self._movement("down", None, "Cannot close cover")

    async def async_stop_cover(self, **kwargs: Any) -> None:
        await self._command_and_apply("stop", None, "Cannot stop cover")

    async def async_set_cover_position(self, **kwargs: Any) -> None:
        opening = _allowed_opening(self._device, kwargs[ATTR_POSITION])
        await self._movement("open", {"open": opening}, "Cannot set cover position")

    async def async_set_cover_tilt_position(self, **kwargs: Any) -> None:
        await self._movement("tilt", {"tilt": kwargs[ATTR_TILT_POSITION]}, "Cannot set cover tilt")
