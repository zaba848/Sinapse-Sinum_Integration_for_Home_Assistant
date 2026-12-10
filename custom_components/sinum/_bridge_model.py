"""Pure helpers for the Home Assistant bridge custom device (what to create, find and update)."""

from __future__ import annotations

import json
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


def _elements(device: Mapping[str, Any] | None) -> list[dict[str, Any]]:
    elements = (device or {}).get("elements")
    return elements if isinstance(elements, list) else []


def _find_element(device: Mapping[str, Any] | None, name: str) -> dict[str, Any] | None:
    return next((e for e in _elements(device) if e.get("name") == name), None)


def set_element_value(device: dict[str, Any], name: str, value: Any) -> bool:
    """Write a new value into the named element of a stored device; False when it is not there."""
    element = _find_element(device, name)
    if element is None:
        return False
    element["value"] = value
    return True


def element_value(device: Mapping[str, Any] | None, name: str) -> str | None:
    """The text value of a named element of a stored device, or None."""
    element = _find_element(device, name)
    value = element.get("value") if element else None
    return value if isinstance(value, str) else None


_EVENT_KEYS = ("seq", "name", "payload", "time", "truncated")


def _decode(text: str) -> Any:
    try:
        return json.loads(text)
    except ValueError:
        return None


def _pick(body: Mapping[str, Any], keys: tuple[str, ...]) -> dict[str, Any]:
    return {key: body[key] for key in keys if key in body}


def parse_bridge_event(text: str) -> dict[str, Any] | None:
    """Event data from the text the bridge writes (``{"seq", "name", "payload", ...}``)."""
    body = _decode(text)
    if not isinstance(body, dict) or not isinstance(body.get("name"), str):
        return None
    return _pick(body, _EVENT_KEYS)
