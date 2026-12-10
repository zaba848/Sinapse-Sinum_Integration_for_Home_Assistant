"""Install and update the Home Assistant bridge custom device on the hub.

The bridge is a custom device written in Lua. It carries Home Assistant notifications to the hub,
hub events back to Home Assistant, and calls into the user's ``ha_functions`` extension. It is found
by ``integration_uid``, so several Home Assistant instances on one hub share a single bridge.
"""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING, Any

from homeassistant.exceptions import HomeAssistantError

from ._bridge_model import bridge_is_outdated, build_bridge_device, find_bridge, update_payload
from .api import SinumAuthError, SinumConnectionError, SinumNotSupportedError
from .const import BRIDGE_VERSION

if TYPE_CHECKING:  # pragma: no cover
    from .coordinator import SinumCoordinator

_LOGGER = logging.getLogger(__name__)

_HUB_ERRORS = (SinumAuthError, SinumConnectionError, SinumNotSupportedError)


async def _create(coordinator: SinumCoordinator) -> dict[str, Any] | None:
    try:
        device = await coordinator.client.create_virtual_device(build_bridge_device())
    except _HUB_ERRORS as err:
        _LOGGER.warning("Could not install the Home Assistant bridge on the hub: %s", err)
        return None
    if not isinstance(device, dict) or not device.get("id"):
        _LOGGER.warning("Could not install the Home Assistant bridge: the hub answered with no id")
        return None
    coordinator.virtual_devices[int(device["id"])] = device
    return device


async def _update_if_outdated(
    coordinator: SinumCoordinator, installed: dict[str, Any]
) -> dict[str, Any]:
    if not bridge_is_outdated(installed):
        return installed
    try:
        await coordinator.client.patch_virtual_device(installed["id"], update_payload(installed))
    except _HUB_ERRORS as err:
        _LOGGER.warning("Could not update the Home Assistant bridge on the hub: %s", err)
        return installed
    updated = {**installed, "integration_version": BRIDGE_VERSION, "version": BRIDGE_VERSION}
    coordinator.virtual_devices[int(installed["id"])] = updated
    return updated


async def ensure_bridge(coordinator: SinumCoordinator, enabled: bool) -> int | None:
    """Create or update the bridge when needed; return its device id, or None.

    Never raises: a hub that refuses (old firmware, read-only token) costs one warning.
    """
    if not enabled:
        return None
    installed = find_bridge(coordinator.virtual_devices)
    device = await (
        _create(coordinator) if installed is None else _update_if_outdated(coordinator, installed)
    )
    coordinator.bridge_device_id = int(device["id"]) if device else None
    return coordinator.bridge_device_id


async def remove_bridge(coordinator: SinumCoordinator) -> bool:
    """Delete the bridge from the hub; False when none is installed. Raises when the hub refuses."""
    bridge_id = coordinator.bridge_device_id
    if bridge_id is None:
        return False
    try:
        await coordinator.client.delete_virtual_device(bridge_id)
    except _HUB_ERRORS as err:
        raise HomeAssistantError(f"Could not remove the Home Assistant bridge: {err}") from err
    coordinator.virtual_devices.pop(bridge_id, None)
    coordinator.bridge_device_id = None
    return True
