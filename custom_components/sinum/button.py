from __future__ import annotations

import logging
from typing import Any

from homeassistant.components.button import ButtonEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from . import SinumConfigEntry
from .api import SinumConnectionError, SinumNotSupportedError
from .button_hub import SinumHubRebootButton
from .const import DOMAIN, MANUFACTURER
from .coordinator import SinumCoordinator

PARALLEL_UPDATES = 0

_LOGGER = logging.getLogger(__name__)


async def _load_scenes(coordinator: SinumCoordinator) -> list[dict]:
    cached = getattr(coordinator, "scenes", [])
    scenes: list[dict] = cached if isinstance(cached, list) else []
    if scenes:
        return scenes
    try:
        scenes = await coordinator.client.get_scenes()
        coordinator.scenes = scenes
        return scenes
    except (SinumConnectionError, SinumNotSupportedError):
        _LOGGER.debug("Scenes endpoint not available on this hub firmware")
        return []


async def async_setup_entry(
    hass: HomeAssistant,
    entry: SinumConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    coordinator: SinumCoordinator = entry.runtime_data
    scenes = await _load_scenes(coordinator)
    entities: list[ButtonEntity] = [
        SinumSceneButton(coordinator, scene, entry.entry_id) for scene in scenes
    ]
    entities.append(SinumHubRebootButton(coordinator, entry.entry_id))
    async_add_entities(entities)


class SinumSceneButton(ButtonEntity):
    """A HA button that triggers a Sinum scene/automation."""

    _attr_has_entity_name = True

    def __init__(self, coordinator: SinumCoordinator, scene: dict[str, Any], entry_id: str) -> None:
        self._coordinator = coordinator
        self._scene_id: int = scene["id"]
        scene_name: str = scene.get("name", f"Scene {self._scene_id}")
        self._attr_name = scene_name
        self._attr_unique_id = f"{entry_id}_scene_{self._scene_id}"
        self._attr_icon = "mdi:play-circle-outline"
        hub = coordinator.hub_info
        hub_name = hub.get("name") or "Sinum"
        model = hub.get("device_type") or "sinum"
        sw_version = hub.get("version")
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, f"{entry_id}_scenes")},
            name=f"{hub_name} Scenes",
            manufacturer=MANUFACTURER,
            model=model,
            sw_version=sw_version,
        )

    async def async_press(self) -> None:
        await self._coordinator.client.run_scene(self._scene_id)
        _LOGGER.debug("Triggered Sinum scene %s", self._scene_id)
