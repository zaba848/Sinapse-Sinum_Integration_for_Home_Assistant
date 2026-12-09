"""Shared helpers for entities of the video bus: cameras, NVR channels, intercoms."""

from __future__ import annotations

from functools import partial
from typing import Any

from homeassistant.helpers.device_registry import DeviceInfo

from .const import DOMAIN
from .coordinator import SinumCoordinator

VTYPE_INTERCOM = "intercom"
VTYPE_NVR_CAMERA = "nvr_camera"
VTYPE_INTERCOM_RELAY = "relay"
VTYPE_INTERCOM_TWO_STATE = "two_state_input_sensor"
VTYPE_INTERCOM_MOTION = "motion_sensor"
VTYPE_INTERCOM_LIGHT = "light_sensor"

# The video bus also carries the parts of an intercom. They are not cameras.
INTERCOM_PART_TYPES = frozenset(
    {VTYPE_INTERCOM_RELAY, VTYPE_INTERCOM_TWO_STATE, VTYPE_INTERCOM_MOTION, VTYPE_INTERCOM_LIGHT}
)


def _intercom_of(coordinator: SinumCoordinator, parent_id: Any) -> int | None:
    for device_id, device in coordinator.video_devices.items():
        if device.get("type") == VTYPE_INTERCOM and device.get("parent_id") == parent_id:
            return device_id
    return None


def owner_id(coordinator: SinumCoordinator, device_id: int) -> int:
    """The device an entity is grouped under: the intercom for its parts, else itself."""
    device = coordinator.video_devices.get(device_id, {})
    if device.get("type") not in INTERCOM_PART_TYPES:
        return device_id
    intercom = _intercom_of(coordinator, device.get("parent_id"))
    return device_id if intercom is None else intercom


def video_device_info(coordinator: SinumCoordinator, device_id: int, entry_id: str) -> DeviceInfo:
    """Same identifiers, manufacturer and model as the camera entity, so entries merge."""
    owner = owner_id(coordinator, device_id)
    device = coordinator.video_devices.get(owner, {})
    return DeviceInfo(
        identifiers={(DOMAIN, f"{entry_id}_video_{owner}")},
        name=device.get("name", f"Sinum Camera {owner}"),
        manufacturer="Sinum",
        model=device.get("type", "ip_camera"),
    )


def video_command_method(coordinator: SinumCoordinator) -> Any:
    """``send(device_id, command, body)`` for the video bus (NVR detection switches)."""
    return partial(coordinator.client.command_device, "video")
