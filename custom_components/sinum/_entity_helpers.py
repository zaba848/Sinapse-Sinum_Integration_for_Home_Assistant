"""What the Sinum entities share: availability, multi-hub device names, the parent via_device."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from homeassistant.helpers.device_registry import DeviceInfo

from .const import DOMAIN

if TYPE_CHECKING:  # pragma: no cover
    from .coordinator import SinumCoordinator


class SinumDeviceAvailableMixin:
    """Marks entity unavailable when its backing device is absent from the coordinator store.

    Mix in *before* CoordinatorEntity so MRO resolves available here first:
        class MyEntity(SinumDeviceAvailableMixin, CoordinatorEntity[SinumCoordinator], ...):

    Also injects the hub name as a prefix in device_info.name so that identically-named
    devices on different hubs get distinct entity_ids in multi-hub setups.
    """

    coordinator: SinumCoordinator
    _attr_device_info: DeviceInfo | None

    @property
    def _device(self) -> dict[str, Any]:
        raise NotImplementedError

    @property
    def available(self) -> bool:
        return super().available and bool(self._device)  # type: ignore[misc]

    @property
    def device_info(self) -> DeviceInfo | None:
        info = self._attr_device_info
        hub_name = _effective_hub_name(self.coordinator)
        if not info or not hub_name:
            return info
        raw_name = info.get("name")
        if not raw_name:
            return info
        return DeviceInfo(**{**info, "name": f"{hub_name}: {raw_name}"})


def _effective_hub_name(coordinator: SinumCoordinator) -> str | None:
    if not coordinator.hub_name:
        return None
    entries = coordinator.hass.config_entries.async_entries(DOMAIN)
    active = sum(not e.disabled_by for e in entries)
    if active <= 1:
        return None
    return coordinator.hub_name


def hub_prefixed_name(coordinator: SinumCoordinator, name: str) -> str:
    hub = _effective_hub_name(coordinator)
    return f"{hub}: {name}" if hub else name


def via_device_for(device: dict[str, Any], entry_id: str) -> tuple[str, str] | None:
    """Return (DOMAIN, unique_key) for the parent hardware device, or None."""
    cls = device.get("_parent_class")
    pid = device.get("_parent_id")
    if cls and pid is not None:
        return (DOMAIN, f"{entry_id}_parent_{cls}_{pid}")
    return None
