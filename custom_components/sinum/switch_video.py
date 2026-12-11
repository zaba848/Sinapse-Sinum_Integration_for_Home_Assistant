"""Switches of the video bus: intercom relays and NVR detection switches (API 1.26).

An intercom relay is a normal relay (PATCH ``state``). An NVR channel's detections are switched
with the ``enable_detection`` / ``disable_detection`` commands; the recorder applies them in the
background (the answer only says "accepted"), so the state is not guessed: ``detections_enabled``
updates once the recorder reports it.
"""

from __future__ import annotations

from typing import Any

from homeassistant.components.switch import SwitchEntity
from homeassistant.const import EntityCategory
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from ._entity_helpers import SinumDeviceAvailableMixin
from ._video_helpers import (
    VTYPE_INTERCOM_RELAY,
    VTYPE_NVR_CAMERA,
    video_command_method,
    video_device_info,
)
from .coordinator import SinumCoordinator


class _VideoSwitch(SinumDeviceAvailableMixin, CoordinatorEntity[SinumCoordinator], SwitchEntity):
    _attr_has_entity_name = True

    def __init__(
        self, coordinator: SinumCoordinator, device_id: int, entry_id: str, key: str
    ) -> None:
        super().__init__(coordinator)
        self._device_id = device_id
        self._attr_unique_id = f"{entry_id}_video_{device_id}_{key}"
        self._attr_device_info = video_device_info(coordinator, device_id, entry_id)

    @property
    def _device(self) -> dict[str, Any]:
        return self.coordinator.video_devices.get(self._device_id, {})

    def _apply(self, updated: dict[str, Any]) -> None:
        device = self.coordinator.video_devices.get(self._device_id)
        if device is not None:
            device.update(updated)
        self.async_write_ha_state()


class SinumIntercomRelaySwitch(_VideoSwitch):
    """Output of an intercom (door opener, gate, light)."""

    _attr_icon = "mdi:electric-switch"

    def __init__(self, coordinator: SinumCoordinator, device_id: int, entry_id: str) -> None:
        super().__init__(coordinator, device_id, entry_id, "relay")
        self._attr_name = coordinator.video_devices.get(device_id, {}).get("name")

    @property
    def is_on(self) -> bool | None:
        state = self._device.get("state")
        return None if state is None else bool(state)

    async def _patch(self, value: bool, err_msg: str) -> None:
        try:
            updated = await self.coordinator.client.patch_video_device(
                self._device_id, {"state": value}
            )
        except Exception as err:
            raise HomeAssistantError(f"{err_msg}: {err}") from err
        self._apply(updated)

    async def async_turn_on(self, **kwargs: Any) -> None:
        await self._patch(True, "Cannot turn on")

    async def async_turn_off(self, **kwargs: Any) -> None:
        await self._patch(False, "Cannot turn off")


class SinumNvrDetectionSwitch(_VideoSwitch):
    """One detection of an NVR channel (``detections_enabled``)."""

    _attr_translation_key = "nvr_detection"
    _attr_entity_category = EntityCategory.CONFIG

    def __init__(
        self, coordinator: SinumCoordinator, device_id: int, entry_id: str, detection: str
    ) -> None:
        super().__init__(coordinator, device_id, entry_id, f"detection_{detection}_enabled")
        self._detection = detection
        self._attr_translation_placeholders = {"detection": detection.replace("_", " ")}

    @property
    def is_on(self) -> bool | None:
        enabled = (self._device.get("detections_enabled") or {}).get(self._detection)
        return None if enabled is None else bool(enabled)

    async def _command(self, command: str, err_msg: str) -> None:
        try:
            updated = await video_command_method(self.coordinator)(
                self._device_id, command, {command: self._detection}
            )
        except Exception as err:
            raise HomeAssistantError(f"{err_msg}: {err}") from err
        self._apply(updated)

    async def async_turn_on(self, **kwargs: Any) -> None:
        await self._command("enable_detection", "Cannot enable detection")

    async def async_turn_off(self, **kwargs: Any) -> None:
        await self._command("disable_detection", "Cannot disable detection")


def _nvr_switches(
    coordinator: SinumCoordinator, device_id: int, device: dict[str, Any], entry_id: str
) -> list[_VideoSwitch]:
    return [
        SinumNvrDetectionSwitch(coordinator, device_id, entry_id, detection)
        for detection in device.get("detections_enabled") or {}
    ]


def _switches_for(
    coordinator: SinumCoordinator, device_id: int, device: dict[str, Any], entry_id: str
) -> list[_VideoSwitch]:
    kind = device.get("type")
    if kind == VTYPE_INTERCOM_RELAY:
        return [SinumIntercomRelaySwitch(coordinator, device_id, entry_id)]
    if kind == VTYPE_NVR_CAMERA:
        return _nvr_switches(coordinator, device_id, device, entry_id)
    return []


def build_video_switches(coordinator: SinumCoordinator, entry_id: str) -> list[_VideoSwitch]:
    return [
        switch
        for device_id, device in coordinator.video_devices.items()
        for switch in _switches_for(coordinator, device_id, device, entry_id)
    ]
