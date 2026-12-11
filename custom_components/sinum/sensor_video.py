"""Sensors of the video bus: intercom light sensor and NVR last detection (API 1.26)."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.const import LIGHT_LUX
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from ._entity_helpers import SinumDeviceAvailableMixin
from ._video_helpers import VTYPE_INTERCOM_LIGHT, VTYPE_NVR_CAMERA, video_device_info
from .coordinator import SinumCoordinator

# Nvr.DetectionEventType
NVR_DETECTION_EVENTS = [
    "motion",
    "human",
    "vehicle",
    "line_crossing",
    "intrusion",
    "region_enter",
    "region_exit",
    "video_tamper",
    "alarm_in",
    "face",
    "plate",
]


@dataclass(frozen=True, kw_only=True)
class SinumVideoSensorDescription(SensorEntityDescription):
    value_fn: Callable[[dict[str, Any]], Any]


def _last_detection_type(device: dict[str, Any]) -> str | None:
    return (device.get("last_detection") or {}).get("type")


_VIDEO_SENSORS: dict[str, tuple[SinumVideoSensorDescription, ...]] = {
    VTYPE_INTERCOM_LIGHT: (
        SinumVideoSensorDescription(
            key="illuminance",
            value_fn=lambda d: d.get("illuminance"),
            device_class=SensorDeviceClass.ILLUMINANCE,
            state_class=SensorStateClass.MEASUREMENT,
            native_unit_of_measurement=LIGHT_LUX,
        ),
    ),
    VTYPE_NVR_CAMERA: (
        SinumVideoSensorDescription(
            key="last_detection",
            value_fn=_last_detection_type,
            device_class=SensorDeviceClass.ENUM,
            options=NVR_DETECTION_EVENTS,
            translation_key="nvr_last_detection",
        ),
    ),
}


class SinumVideoSensor(
    SinumDeviceAvailableMixin, CoordinatorEntity[SinumCoordinator], SensorEntity
):
    _attr_has_entity_name = True
    entity_description: SinumVideoSensorDescription

    def __init__(
        self,
        coordinator: SinumCoordinator,
        device_id: int,
        entry_id: str,
        description: SinumVideoSensorDescription,
    ) -> None:
        super().__init__(coordinator)
        self.entity_description = description
        self._device_id = device_id
        self._attr_unique_id = f"{entry_id}_video_{device_id}_{description.key}"
        self._attr_device_info = video_device_info(coordinator, device_id, entry_id)

    @property
    def _device(self) -> dict[str, Any]:
        return self.coordinator.video_devices.get(self._device_id, {})

    @property
    def native_value(self) -> Any:
        value = self.entity_description.value_fn(self._device)
        options = self.entity_description.options
        if options and value not in options:
            return None  # a detection this version does not know: unknown, not an exception
        return value

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        if self.entity_description.key != "last_detection":
            return {}
        seconds = self._device.get("time_since_detection")
        return {} if seconds is None or seconds < 0 else {"seconds_since_detection": seconds}


def build_video_sensors(coordinator: SinumCoordinator, entry_id: str) -> list[SinumVideoSensor]:
    return [
        SinumVideoSensor(coordinator, device_id, entry_id, description)
        for device_id, device in coordinator.video_devices.items()
        for description in _VIDEO_SENSORS.get(str(device.get("type")), ())
    ]
