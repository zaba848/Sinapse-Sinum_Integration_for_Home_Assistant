"""Pure helpers for the Home Assistant bridge custom device (what to create, find and update)."""

from __future__ import annotations

import uuid
from collections.abc import Mapping
from typing import Any

from .const import (
    BRIDGE_ELEMENT_EVENT,
    BRIDGE_ELEMENT_STATUS,
    BRIDGE_EXTENSION_NAME,
    BRIDGE_MODEL,
    BRIDGE_NAME,
    BRIDGE_UID,
    BRIDGE_VERSION,
)
from .lua_ha_bridge import BRIDGE_LUA, EXTENSION_LUA

_BRIDGE_ELEMENT_NAMES = (BRIDGE_ELEMENT_STATUS, BRIDGE_ELEMENT_EVENT)


def _text_element(name: str) -> dict[str, Any]:
    return {
        "type": "text",
        "name": name,
        "uuid": str(uuid.uuid4()),
        "enabled": True,
        "visibility": "visible",
        "value": "",
        "text_id": 0,
        "icon": "",
        "font_weight": "normal",
        "font_size": "normal",
        "on_change": "",
    }


def build_bridge_device() -> dict[str, Any]:
    """Body for POST /devices/virtual that creates the bridge (verified on firmware 1.26.0-alpha.10)."""
    return {
        "type": "custom_device",
        "variant": "generic",
        "name": BRIDGE_NAME,
        "enabled": True,
        "bannable": False,
        "version": BRIDGE_VERSION,
        "lua": BRIDGE_LUA,
        "elements": [_text_element(name) for name in _BRIDGE_ELEMENT_NAMES],
        "components": [],
        "lua_extensions": [{"name": BRIDGE_EXTENSION_NAME, "script": EXTENSION_LUA}],
        "integration_uid": BRIDGE_UID,
        "integration_model": BRIDGE_MODEL,
        "integration_version": BRIDGE_VERSION,
    }


def find_bridge(devices: Mapping[Any, Any]) -> dict[str, Any] | None:
    """The bridge among the hub's virtual devices, matched by integration_uid."""
    for device in devices.values():
        if isinstance(device, dict) and device.get("integration_uid") == BRIDGE_UID:
            return device
    return None


def _version_tuple(version: Any) -> tuple[int, ...]:
    try:
        return tuple(int(part) for part in str(version).split("."))
    except ValueError:
        return ()


def bridge_is_outdated(device: Mapping[str, Any]) -> bool:
    """True when the installed bridge is older than this integration's (a newer one is left alone)."""
    return _version_tuple(device.get("integration_version")) < _version_tuple(BRIDGE_VERSION)


def _existing_elements(existing: Mapping[str, Any]) -> list[dict[str, Any]]:
    return [dict(element) for element in existing.get("elements") or []]


def _missing_elements(elements: list[dict[str, Any]]) -> list[dict[str, Any]]:
    present = {element.get("name") for element in elements}
    return [_text_element(name) for name in _BRIDGE_ELEMENT_NAMES if name not in present]


def update_payload(existing: Mapping[str, Any]) -> dict[str, Any]:
    """Body for PATCH /devices/virtual/<id>: new code and versions, elements kept (PATCH replaces them).

    ``lua_extensions`` is left out on purpose: the user's ``ha_functions`` survives the update.
    """
    elements = _existing_elements(existing)
    return {
        "lua": BRIDGE_LUA,
        "elements": elements + _missing_elements(elements),
        "integration_version": BRIDGE_VERSION,
        "version": BRIDGE_VERSION,
    }
