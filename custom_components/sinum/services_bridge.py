"""Services that use the Home Assistant bridge custom device on the hub."""

from __future__ import annotations

from collections.abc import Awaitable, Callable

import voluptuous as vol
from homeassistant.core import HomeAssistant, ServiceCall
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import config_validation as cv

from ._bridge_commands import call_hub_function
from .bridge import ensure_bridge, remove_bridge
from .const import (
    ATTR_ARGUMENT,
    ATTR_ENTRY_ID,
    ATTR_FUNCTION,
    CONF_BRIDGE_ENABLED,
    SERVICE_CALL_HUB_FUNCTION,
    SERVICE_INSTALL_BRIDGE,
    SERVICE_REMOVE_BRIDGE,
)
from .coordinator import SinumCoordinator

Selector = Callable[[HomeAssistant, str | None], SinumCoordinator]
Handler = Callable[[ServiceCall], Awaitable[None]]

CALL_HUB_FUNCTION_SCHEMA = vol.Schema(
    {
        vol.Optional(ATTR_ENTRY_ID): cv.string,
        vol.Required(ATTR_FUNCTION): cv.string,
        vol.Optional(ATTR_ARGUMENT): vol.Any(str, int, float, bool, dict, list),
    }
)
ENTRY_ONLY_SCHEMA = vol.Schema({vol.Optional(ATTR_ENTRY_ID): cv.string})


def _apply_bridge_option(hass: HomeAssistant, coordinator: SinumCoordinator, enabled: bool) -> None:
    """Remember the choice; the entry reloads so the bridge entities appear or go away."""
    entry = coordinator.config_entry
    changed = hass.config_entries.async_update_entry(
        entry, options={**entry.options, CONF_BRIDGE_ENABLED: enabled}
    )
    if not changed:  # an unchanged option does not trigger the reload listener
        hass.config_entries.async_schedule_reload(entry.entry_id)


def bridge_service_handlers(
    hass: HomeAssistant, select: Selector
) -> dict[str, tuple[Handler, vol.Schema]]:
    """The admin-only bridge services: name -> (handler, schema)."""

    async def handle_call_hub_function(call: ServiceCall) -> None:
        coordinator = select(hass, call.data.get(ATTR_ENTRY_ID))
        await call_hub_function(coordinator, call.data[ATTR_FUNCTION], call.data.get(ATTR_ARGUMENT))

    async def handle_install_bridge(call: ServiceCall) -> None:
        coordinator = select(hass, call.data.get(ATTR_ENTRY_ID))
        if await ensure_bridge(coordinator, True) is None:
            raise HomeAssistantError("Could not install the Home Assistant bridge; see the log")
        _apply_bridge_option(hass, coordinator, True)

    async def handle_remove_bridge(call: ServiceCall) -> None:
        coordinator = select(hass, call.data.get(ATTR_ENTRY_ID))
        await remove_bridge(coordinator)
        _apply_bridge_option(hass, coordinator, False)

    handlers: dict[str, tuple[Handler, vol.Schema]] = {
        SERVICE_CALL_HUB_FUNCTION: (handle_call_hub_function, CALL_HUB_FUNCTION_SCHEMA),
        SERVICE_INSTALL_BRIDGE: (handle_install_bridge, ENTRY_ONLY_SCHEMA),
        SERVICE_REMOVE_BRIDGE: (handle_remove_bridge, ENTRY_ONLY_SCHEMA),
    }
    return handlers
