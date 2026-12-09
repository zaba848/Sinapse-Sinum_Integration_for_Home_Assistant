"""List-response normalisation helpers shared across API mixins."""

from __future__ import annotations

from typing import Any


def _dict_list(items: Any) -> list[dict[str, Any]]:
    """Return only dictionary items from a list-like API collection."""
    if not isinstance(items, list):
        return []
    return [item for item in items if isinstance(item, dict)]


def _extract_from_value(value: Any) -> list[dict[str, Any]] | None:
    if isinstance(value, list):
        return _dict_list(value)
    if isinstance(value, dict):
        nested = _list_result(value)
        return nested or None
    return None


def _extract_by_keys(result: dict[str, Any], keys: tuple[str, ...]) -> list[dict[str, Any]] | None:
    for key in keys:
        extracted = _extract_from_value(result.get(key))
        if extracted is not None:
            return extracted
    return None


def _flatten_values(result: dict[str, Any]) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    for value in result.values():
        _append_value_to_flat_list(out, value)
    return out


def _append_value_to_flat_list(out: list[dict[str, Any]], value: Any) -> None:
    if isinstance(value, list):
        out.extend(_dict_list(value))
    elif isinstance(value, dict) and "id" in value:
        out.append(value)


def _list_result_from_dict(
    result: dict[str, Any], preferred_keys: tuple[str, ...]
) -> list[dict[str, Any]]:
    extracted = _extract_by_keys(result, (*preferred_keys, "items", "devices", "results", "data"))
    if extracted is not None:
        return extracted
    if "id" in result:
        return [result]
    return _flatten_values(result)


def _list_result(result: Any, *preferred_keys: str) -> list[dict[str, Any]]:
    """Normalize Sinum list responses across firmware variants.

    Most documented endpoints return a bare list after the {"data": ...} envelope
    is unwrapped. Some firmware builds return maps keyed by id/bus, or wrap the
    list once more in keys such as "items" or "devices".
    """
    if isinstance(result, list):
        return _dict_list(result)
    if not isinstance(result, dict):
        return []
    return _list_result_from_dict(result, preferred_keys)


# Pre-1.26 ``PATCH {"command": ...}`` bodies for commands that take no parameters.
_LEGACY_FIXED: dict[str, dict[str, Any]] = {
    "up": {"command": "open", "opening_percentage": 100},
    "down": {"command": "open", "opening_percentage": 0},
    "stop": {"command": "stop"},
    "full_open": {"command": "full_open"},
    "close": {"command": "close"},
    "lock": {"command": "lock"},
    "unlock": {"command": "unlock"},
}

# Commands whose single documented parameter maps onto a differently named legacy field.
_LEGACY_PARAM: dict[str, tuple[str, str]] = {
    "open": ("open", "opening_percentage"),
    "tilt": ("tilt", "tilt_percentage"),
}


def _legacy_param_payload(command: str, body: dict[str, Any] | None) -> dict[str, Any] | None:
    spec = _LEGACY_PARAM.get(command)
    params = body or {}
    if spec is None or spec[0] not in params:
        return None
    return {"command": command, spec[1]: params[spec[0]]}


def _legacy_command_payload(command: str, body: dict[str, Any] | None) -> dict[str, Any] | None:
    """Translate a documented device command into the pre-1.26 PATCH body.

    Only a fallback for hubs that answer 404 on ``/command/<command>``. Returns None
    when the command never had a legacy equivalent.
    """
    if command in _LEGACY_FIXED:
        return dict(_LEGACY_FIXED[command])
    return _legacy_param_payload(command, body)
