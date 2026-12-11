"""Shared helpers for OCPP car charger entities (bus ``ocpp``, Sinum API 1.26)."""

from __future__ import annotations

from functools import partial
from typing import Any

from homeassistant.helpers.device_registry import DeviceInfo

from ._entity_helpers import via_device_for
from .const import DOMAIN, MANUFACTURER, OCPP_PARENT_CLASS, OTYPE_CAR_CHARGER
from .coordinator import SinumCoordinator


def ocpp_device_info(coordinator: SinumCoordinator, device_id: int, entry_id: str) -> DeviceInfo:
    """Device registry entry of a charger; the charge point (parent) is its ``via_device``."""
    device = coordinator.ocpp_devices.get(device_id, {})
    return DeviceInfo(
        identifiers={(DOMAIN, f"{entry_id}_ocpp_{device_id}")},
        name=(device.get("name") or f"Charger {device_id}").strip(),
        manufacturer=MANUFACTURER,
        model=device.get("_parent_model") or "Sinum OCPP Car Charger",
        serial_number=device.get("charge_point_id"),
        sw_version=device.get("software_version"),
        via_device=via_device_for(device, entry_id),
    )


def car_chargers(coordinator: SinumCoordinator) -> list[tuple[int, dict[str, Any]]]:
    """(id, device) of every OCPP device that is a car charger."""
    return [
        (device_id, device)
        for device_id, device in coordinator.ocpp_devices.items()
        if device.get("type", OTYPE_CAR_CHARGER) == OTYPE_CAR_CHARGER
    ]


def charge_point(coordinator: SinumCoordinator, device: dict[str, Any]) -> dict[str, Any] | None:
    """The charge point (parent device) the charger belongs to, from the parent-devices list.

    The list holds the parents of every bus and an id is only unique within one class, so the
    class is part of the match (a hub with an alarm system or modules had a parent with id 1 first).
    """
    key = (OCPP_PARENT_CLASS, device.get("parent_id"))
    return next(
        (p for p in coordinator.parent_devices if (p.get("class"), p.get("id")) == key), None
    )


def ocpp_command_method(coordinator: SinumCoordinator) -> Any:
    """``send(device_id, command, body)`` for the OCPP bus (``start_charge`` / ``stop_charge``)."""
    return partial(coordinator.client.command_device, "ocpp")
