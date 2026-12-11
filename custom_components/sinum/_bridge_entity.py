"""What the bridge entities share: the stored bridge device and its Home Assistant device."""

from __future__ import annotations

from typing import Any

from homeassistant.helpers.device_registry import DeviceInfo

from ._entity_helpers import hub_prefixed_name
from .const import BRIDGE_NAME, BRIDGE_VERSION, DOMAIN, MANUFACTURER
from .coordinator import SinumCoordinator


def stored_bridge(coordinator: SinumCoordinator) -> dict[str, Any] | None:
    bridge_id = coordinator.bridge_device_id
    return None if bridge_id is None else coordinator.virtual_devices.get(bridge_id)


def bridge_device_info(coordinator: SinumCoordinator, entry_id: str) -> DeviceInfo:
    installed = stored_bridge(coordinator) or {}
    return DeviceInfo(
        identifiers={(DOMAIN, f"{entry_id}_bridge")},
        name=hub_prefixed_name(coordinator, BRIDGE_NAME),
        manufacturer=MANUFACTURER,
        model=BRIDGE_NAME,
        sw_version=installed.get("integration_version") or BRIDGE_VERSION,
        via_device=(DOMAIN, f"{entry_id}_hub"),
    )
