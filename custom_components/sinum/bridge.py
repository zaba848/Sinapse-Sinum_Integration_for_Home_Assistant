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
from .api import SinumAuthError, SinumClient, SinumConnectionError, SinumNotSupportedError
from .const import BRIDGE_UID, BRIDGE_VERSION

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


def _is_listed_bridge(device: Any) -> bool:
    return (
        isinstance(device, dict)
        and device.get("integration_uid") == BRIDGE_UID
        and device.get("id") is not None
    )


async def _listed_bridges(client: SinumClient) -> dict[int, dict[str, Any]]:
    """The bridges the hub lists right now, by id. Raises a hub error when the list is unreadable."""
    listed = await client.get_virtual_devices()
    return {int(device["id"]): device for device in listed if _is_listed_bridge(device)}


async def _adopt(coordinator: SinumCoordinator, device: dict[str, Any]) -> dict[str, Any]:
    coordinator.virtual_devices[int(device["id"])] = device
    return await _update_if_outdated(coordinator, device)


async def _drop_duplicate(
    coordinator: SinumCoordinator, duplicate_id: int, keep: dict[str, Any]
) -> dict[str, Any]:
    try:
        await coordinator.client.delete_virtual_device(duplicate_id)
    except _HUB_ERRORS as err:
        _LOGGER.warning(
            "Could not remove the duplicate Home Assistant bridge %s: %s", duplicate_id, err
        )
    coordinator.virtual_devices.pop(duplicate_id, None)
    return await _adopt(coordinator, keep)


async def _keep_oldest(coordinator: SinumCoordinator, created: dict[str, Any]) -> dict[str, Any]:
    """Another Home Assistant may have installed at the same moment: the lowest id stays."""
    try:
        listed = await _listed_bridges(coordinator.client)
    except _HUB_ERRORS:
        return created
    created_id = int(created["id"])
    oldest_id = min(listed, default=created_id)
    if oldest_id >= created_id:
        return created
    return await _drop_duplicate(coordinator, created_id, listed[oldest_id])


async def _create_once(coordinator: SinumCoordinator) -> dict[str, Any] | None:
    created = await _create(coordinator)
    return await _keep_oldest(coordinator, created) if created else None


async def _install(coordinator: SinumCoordinator) -> dict[str, Any] | None:
    """Adopt the bridge the hub already has, or create it.

    The coordinator's store cannot say the bridge is missing: when the device list fails it keeps
    its old (first time: empty) copy, and creating then would leave a second bridge behind.
    """
    try:
        listed = await _listed_bridges(coordinator.client)
    except _HUB_ERRORS as err:
        _LOGGER.warning(
            "Could not check the hub for the Home Assistant bridge, not installing it now: %s", err
        )
        return None
    if listed:
        return await _adopt(coordinator, listed[min(listed)])
    return await _create_once(coordinator)


async def ensure_bridge(coordinator: SinumCoordinator, enabled: bool) -> int | None:
    """Create or update the bridge when needed; return its device id, or None.

    Never raises: a hub that refuses (old firmware, read-only token) costs one warning.
    """
    coordinator.bridge_enabled = enabled
    if not enabled:
        return None
    installed = find_bridge(coordinator.virtual_devices)
    device = await (
        _install(coordinator) if installed is None else _update_if_outdated(coordinator, installed)
    )
    coordinator.bridge_device_id = int(device["id"]) if device else None
    return coordinator.bridge_device_id


def _known_bridge_id(coordinator: SinumCoordinator) -> int | None:
    """The bridge in use, else one the off option left on the hub."""
    if coordinator.bridge_device_id is not None:
        return coordinator.bridge_device_id
    found = find_bridge(coordinator.virtual_devices)
    return int(found["id"]) if found else None


async def remove_bridge(coordinator: SinumCoordinator) -> bool:
    """Delete the bridge from the hub; False when none is installed. Raises when the hub refuses."""
    bridge_id = _known_bridge_id(coordinator)
    if bridge_id is None:
        return False
    try:
        await coordinator.client.delete_virtual_device(bridge_id)
    except _HUB_ERRORS as err:
        raise HomeAssistantError(f"Could not remove the Home Assistant bridge: {err}") from err
    coordinator.virtual_devices.pop(bridge_id, None)
    coordinator.bridge_device_id = None
    return True
