"""Alarm control panel for Sinum alarm zones.

API: GET /api/v1/devices/alarm-system  — list of alarm_zone devices
     GET /api/v1/devices/alarm-system/{id}  — single zone
     POST /api/v1/devices/alarm-system/{id}/command/arm     — arm with PIN
     POST /api/v1/devices/alarm-system/{id}/command/disarm  — disarm with PIN

State fields:
  zone_status : "armed" | "disarmed"
  violated    : bool  — zone sensor currently tripped

HA state mapping:
  violated=True                              → TRIGGERED
  zone_status="armed"                        → ARMED_AWAY
  zone_status="exit_time"                    → ARMING   (armed, exit delay running)
  zone_status="entry_time"                   → PENDING  (sensor tripped, entry delay running)
  zone_status="violated"/"fire"/"emergency"/"flooding" → TRIGGERED
  default                                    → DISARMED

The hub arms a zone with one command (`arm` takes only the PIN; a lab board armed a virtual zone identically
with and without an extra `mode` key), so only ARM_AWAY is offered.

A virtual alarm system answers a command with HTTP 200 whatever the PIN, and leaves the zone as it was when the
PIN is wrong (checked on a lab board). The panel therefore compares the zone after the command with what was
asked for and raises an error, otherwise a wrong PIN would look like nothing happened.
"""

from __future__ import annotations

import logging
from typing import Any

from homeassistant.components.alarm_control_panel import (
    AlarmControlPanelEntity,
    AlarmControlPanelEntityFeature,
    AlarmControlPanelState,
    CodeFormat,
)
from homeassistant.core import HomeAssistant, callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from . import SinumConfigEntry
from ._entity_helpers import SinumDeviceAvailableMixin
from .api import SinumConnectionError, SinumNotSupportedError
from .const import DOMAIN, MANUFACTURER
from .coordinator import SinumCoordinator

PARALLEL_UPDATES = 0

_LOGGER = logging.getLogger(__name__)

_VIRTUAL_ALARM_SYSTEM = "virtual_alarm_system"

_ZONE_STATUS_STATES = {
    "armed": AlarmControlPanelState.ARMED_AWAY,
    "exit_time": AlarmControlPanelState.ARMING,
    "entry_time": AlarmControlPanelState.PENDING,
    "violated": AlarmControlPanelState.TRIGGERED,
    "fire": AlarmControlPanelState.TRIGGERED,
    "emergency": AlarmControlPanelState.TRIGGERED,
    "flooding": AlarmControlPanelState.TRIGGERED,
}


def _format_alarm_inputs(inputs: list) -> list[str]:
    return [f"{i['class']}/{i['id']}" for i in inputs]


def _alarm_zone_dict(devices: list[dict]) -> dict[int, dict]:
    return {int(d["id"]): d for d in devices if "id" in d}


async def _fetch_alarm_devices(coordinator: SinumCoordinator) -> list[dict]:
    try:
        devices = await coordinator.client.get_alarm_devices()
        coordinator.alarm_zones = _alarm_zone_dict(devices)
        return devices
    except (SinumConnectionError, SinumNotSupportedError):
        _LOGGER.debug("Alarm system endpoint not available on this hub")
        return []


async def async_setup_entry(
    hass: HomeAssistant,
    entry: SinumConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    coordinator: SinumCoordinator = entry.runtime_data
    cached = getattr(coordinator, "alarm_zones", {})
    if isinstance(cached, dict) and cached:
        alarm_devices = list(cached.values())
    else:
        alarm_devices = await _fetch_alarm_devices(coordinator)
    entities = [SinumAlarmZone(coordinator, d, entry.entry_id) for d in alarm_devices]
    async_add_entities(entities)


class SinumAlarmZone(
    SinumDeviceAvailableMixin, CoordinatorEntity[SinumCoordinator], AlarmControlPanelEntity
):
    """Alarm zone from the Sinum alarm system."""

    _attr_has_entity_name = True
    _attr_name = None
    _attr_supported_features = AlarmControlPanelEntityFeature.ARM_AWAY
    _attr_code_arm_required = True
    _attr_code_format = CodeFormat.NUMBER
    _attr_icon = "mdi:shield-home"

    def __init__(
        self,
        coordinator: SinumCoordinator,
        device: dict[str, Any],
        entry_id: str,
    ) -> None:
        super().__init__(coordinator)
        self._zone_id: int = int(device["id"])
        name: str = device.get("name", f"Alarm zone {self._zone_id}")
        self._attr_unique_id = f"{entry_id}_alarm_{self._zone_id}"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, f"{entry_id}_alarm_{self._zone_id}")},
            name=name,
            manufacturer=MANUFACTURER,
            model="Sinum Alarm Zone",
            suggested_area=device.get("_area") or None,
        )

    @property
    def _device(self) -> dict[str, Any]:
        return self.coordinator.alarm_zones.get(self._zone_id, {})

    @property
    def alarm_state(self) -> AlarmControlPanelState | None:
        d = self._device
        if d.get("violated"):
            return AlarmControlPanelState.TRIGGERED
        return _ZONE_STATUS_STATES.get(d.get("zone_status", ""), AlarmControlPanelState.DISARMED)

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        d = self._device
        attrs: dict[str, Any] = {}
        self._add_delay_attributes(attrs, d)
        self._add_armed_mode_attribute(attrs, d)
        self._add_input_attributes(attrs, d)
        return attrs

    def _add_delay_attributes(self, attrs: dict[str, Any], device: dict[str, Any]) -> None:
        if (v := device.get("enter_time_delay")) is not None:
            attrs["entry_delay_s"] = v
        if (v := device.get("exit_time_delay")) is not None:
            attrs["exit_delay_s"] = v

    def _add_armed_mode_attribute(self, attrs: dict[str, Any], device: dict[str, Any]) -> None:
        if (v := device.get("armed_mode")) is not None:
            attrs["armed_mode"] = v

    def _add_input_attributes(self, attrs: dict[str, Any], device: dict[str, Any]) -> None:
        inputs = device.get("associations", {}).get("inputs", [])
        if inputs:
            attrs["inputs"] = _format_alarm_inputs(inputs)

    async def _refresh_zone_state(self) -> None:
        """Fetch this zone's fresh state directly instead of a full coordinator cycle.

        `command_alarm_device` doesn't return the updated device (unlike the
        PATCH endpoints), so a single-zone GET is the fastest way to confirm
        the new armed/disarmed state — a full `async_request_refresh()` would
        wait on every bus on every hub just to learn one zone's status.
        """
        try:
            updated = await self.coordinator.client.get_alarm_device(self._zone_id)
        except SinumConnectionError:
            await self.coordinator.async_request_refresh()
            return
        if isinstance(updated, dict):
            self.coordinator.alarm_zones.setdefault(self._zone_id, {}).update(updated)
        self.async_write_ha_state()

    def _answers_with_final_state(self) -> bool:
        """True for a zone of a virtual alarm system, which has applied a command when it answers.

        A Satel zone follows its panel and may lag behind, so it is not judged by the answer.
        """
        parent_id = self._device.get("parent_id")
        return any(
            p.get("id") == parent_id and p.get("type") == _VIRTUAL_ALARM_SYSTEM
            for p in self.coordinator.parent_devices
        )

    def _raise_if_pin_rejected(self, command: str, armed: bool) -> None:
        if self._answers_with_final_state() and bool(self._device.get("armed")) is not armed:
            raise HomeAssistantError(f"The hub did not {command} the alarm: check the PIN code")

    async def _send_pin_command(self, command: str, code: str | None, armed: bool) -> None:
        if not code:
            raise HomeAssistantError(f"PIN code is required to {command} the alarm")
        try:
            await self.coordinator.client.command_alarm_device(
                self._zone_id, command, {command: str(code)}
            )
        except SinumConnectionError as err:
            raise HomeAssistantError(f"Cannot {command} alarm: {err}") from err
        await self._refresh_zone_state()
        self._raise_if_pin_rejected(command, armed)

    async def async_alarm_arm_away(self, code: str | None = None) -> None:
        await self._send_pin_command("arm", code, armed=True)

    async def async_alarm_disarm(self, code: str | None = None) -> None:
        await self._send_pin_command("disarm", code, armed=False)

    @callback
    def _handle_coordinator_update(self) -> None:
        self.async_write_ha_state()
