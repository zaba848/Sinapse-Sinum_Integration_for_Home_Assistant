"""Shared helpers for cover entity modules."""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from typing import Any

from homeassistant.components.cover import (
    ATTR_CURRENT_POSITION,
    ATTR_CURRENT_TILT_POSITION,
    CoverEntityFeature,
)
from homeassistant.const import STATE_UNAVAILABLE, STATE_UNKNOWN
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.device_registry import DeviceInfo

from .const import DOMAIN, MANUFACTURER
from .coordinator import SinumCoordinator


def _label(device: dict[str, Any]) -> str:
    return (device.get("_device_name") or device.get("name", "")).strip()


def _virtual_device_info(
    coordinator: SinumCoordinator, device_id: int, entry_id: str, model: str
) -> DeviceInfo:
    device = coordinator.virtual_devices.get(device_id, {})
    label = _label(device)
    return DeviceInfo(
        identifiers={(DOMAIN, f"{entry_id}_virtual_{device_id}")},
        name=label,
        manufacturer=MANUFACTURER,
        model=model,
        suggested_area=device.get("_area") or None,
    )


def _apply_restored_position(entity: Any, last: Any) -> None:
    if (v := last.attributes.get(ATTR_CURRENT_POSITION)) is not None:
        entity._attr_current_cover_position = int(v)


def _apply_restored_tilt(entity: Any, last: Any) -> None:
    if (v := last.attributes.get(ATTR_CURRENT_TILT_POSITION)) is not None:
        entity._attr_current_cover_tilt_position = int(v)


async def _restore_cover_from_last_state(entity: Any, restore_tilt: bool) -> None:
    last = await entity.async_get_last_state()
    if last is None or last.state in (STATE_UNAVAILABLE, STATE_UNKNOWN):
        return
    _apply_restored_position(entity, last)
    if restore_tilt:
        _apply_restored_tilt(entity, last)


def _compare_target_current(d: dict[str, Any]) -> int | None:
    """Return (target - current) opening delta, or None if values are missing/invalid."""
    target = d.get("target_opening")
    current = d.get("current_opening")
    if target is None or current is None:
        return None
    try:
        return int(target) - int(current)
    except (TypeError, ValueError):
        return None


LABEL_PERCENT_OPENING_CONTROL = "percent_opening_control"
# Without the percent_opening_control label the hub only accepts these openings.
COARSE_OPENING_STEP = 50


def _tilt_label(device: dict[str, Any]) -> bool:
    return "percent_tilt_control" in (device.get("labels") or ())


def _tilt_values(device: dict[str, Any]) -> bool:
    return (
        "current_tilt" in device
        or "target_tilt" in device
        or device.get("last_set_target_tilt") is not None
    )


def _blind_features(device: dict[str, Any]) -> CoverEntityFeature:
    """Supported features of a blind controller; tilt only when the hub offers it.

    The hub advertises tilt with the ``percent_tilt_control`` label and reports the
    tilt values (``current_tilt`` / ``target_tilt``, or ``last_set_target_tilt`` on a
    virtual integrator) alongside it.
    """
    has_tilt = _tilt_label(device) or _tilt_values(device)
    base = (
        CoverEntityFeature.OPEN
        | CoverEntityFeature.CLOSE
        | CoverEntityFeature.STOP
        | CoverEntityFeature.SET_POSITION
    )
    return base | (CoverEntityFeature.SET_TILT_POSITION if has_tilt else CoverEntityFeature(0))


def _allowed_opening(device: dict[str, Any], position: int) -> int:
    """Snap *position* to 0/50/100 % when the controller lacks percent control.

    Only applied when the hub reports ``labels`` and the label is missing, so
    devices/firmware that don't expose labels keep full 0–100 % control.
    """
    labels = device.get("labels")
    if labels is None or LABEL_PERCENT_OPENING_CONTROL in labels:
        return position
    return int(position / COARSE_OPENING_STEP + 0.5) * COARSE_OPENING_STEP


def _ensure_blind_configured(device: dict[str, Any], name: str | None) -> None:
    """Raise when the hub reports the blind as not calibrated.

    The hub silently ignores open/close commands until configuration is completed
    (fully opened and closed at least once), so fail loudly instead.
    """
    if device.get("configuration_completed") is False:
        raise HomeAssistantError(
            f"Blind '{name}' is not calibrated on the Sinum hub "
            "(configuration_completed=false); run calibration first"
        )


async def _cover_command_and_apply(
    entity: Any,
    store: dict[int, dict[str, Any]],
    device_id: int,
    send: Callable[[int, str, dict[str, Any] | None], Awaitable[dict[str, Any]]],
    command: str,
    body: dict[str, Any] | None,
    err_msg: str,
) -> None:
    """Shared write pattern: send a documented device command, apply the hub's answer.

    The hub answers a command with the updated device, which replaces the cached values
    (the new target shows up as opening/closing right away). Every failure, including a
    hub that ignored the command, surfaces as a HomeAssistantError.
    """
    try:
        updated = await send(device_id, command, body)
    except Exception as err:
        raise HomeAssistantError(f"{err_msg}: {err}") from err
    if device_id in store:
        store[device_id].update(updated)
    entity.async_write_ha_state()
