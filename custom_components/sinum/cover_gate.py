"""Gate cover entity (virtual device)."""

from __future__ import annotations

from typing import Any

from homeassistant.components.cover import CoverDeviceClass, CoverEntity, CoverEntityFeature
from homeassistant.const import STATE_UNAVAILABLE, STATE_UNKNOWN
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.restore_state import RestoreEntity
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from ._bus_registry import virtual_command_method
from ._cover_helpers import _virtual_device_info
from ._entity_helpers import SinumDeviceAvailableMixin
from .const import (
    GATE_STATE_CLOSED,
    GATE_STATE_CLOSING,
    GATE_STATE_MOVING,
    GATE_STATE_NO_MOVE,
    GATE_STATE_OPENING,
)
from .coordinator import SinumCoordinator

# Without a close-status sensor the hub cannot tell where the gate is.
_POSITION_UNKNOWN = (GATE_STATE_MOVING, GATE_STATE_NO_MOVE)


class SinumGateCover(
    SinumDeviceAvailableMixin, CoordinatorEntity[SinumCoordinator], CoverEntity, RestoreEntity
):
    """Gate controller — open/close/stop."""

    _attr_has_entity_name = True
    _attr_name = None
    _attr_device_class = CoverDeviceClass.GATE
    _attr_supported_features = (
        CoverEntityFeature.OPEN | CoverEntityFeature.CLOSE | CoverEntityFeature.STOP
    )

    def __init__(self, coordinator: SinumCoordinator, device_id: int, entry_id: str) -> None:
        super().__init__(coordinator)
        self._device_id = device_id
        self._restored_closed: bool | None = None
        self._attr_unique_id = f"{entry_id}_virtual_{device_id}"
        self._attr_device_info = _virtual_device_info(
            coordinator, device_id, entry_id, "Sinum Gate"
        )

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        if self._device:
            return
        last = await self.async_get_last_state()
        if last is None or last.state in (STATE_UNAVAILABLE, STATE_UNKNOWN):
            return
        self._restored_closed = last.state == GATE_STATE_CLOSED

    @property
    def _device(self) -> dict[str, Any]:
        return self.coordinator.virtual_devices.get(self._device_id, {})

    @property
    def is_closed(self) -> bool | None:
        if self._device:
            state = self._device.get("state")
            if state is None or state in _POSITION_UNKNOWN:
                return None
            return state == GATE_STATE_CLOSED
        return self._restored_closed

    @property
    def is_opening(self) -> bool:
        return self._device.get("state") == GATE_STATE_OPENING

    @property
    def is_closing(self) -> bool:
        return self._device.get("state") == GATE_STATE_CLOSING

    def _apply_answer(self, updated: dict[str, Any], next_state: str | None) -> None:
        device = self.coordinator.virtual_devices.get(self._device_id)
        if device is not None:
            device.update(updated)
            if next_state is not None and updated:
                device["state"] = next_state
        self.async_write_ha_state()

    async def _command(self, command: str, err_msg: str, next_state: str | None = None) -> None:
        """Send a documented gate command and apply the hub's answer.

        A command the hub accepts answers with the gate as it was: the relay pulse is
        asynchronous and the state flips about a second later, so ``next_state`` is set on top
        of the answer. A command that does not apply (for example ``close`` while the gate
        waits for the next step of its step-by-step cycle) answers 304, which arrives here as
        an empty answer; the real state is kept then. Verified on a lab gate, firmware
        1.26.0-alpha.7.
        """
        try:
            updated = await virtual_command_method(self.coordinator)(self._device_id, command, None)
        except Exception as err:
            raise HomeAssistantError(f"{err_msg}: {err}") from err
        self._apply_answer(updated, next_state)

    async def async_open_cover(self, **kwargs: Any) -> None:
        await self._command("full_open", "Cannot open gate", GATE_STATE_OPENING)

    async def async_close_cover(self, **kwargs: Any) -> None:
        await self._command("close", "Cannot close gate", GATE_STATE_CLOSING)

    async def async_stop_cover(self, **kwargs: Any) -> None:
        # The gate may stop at an unknown position: take the state the hub reports.
        await self._command("stop", "Cannot stop gate")
