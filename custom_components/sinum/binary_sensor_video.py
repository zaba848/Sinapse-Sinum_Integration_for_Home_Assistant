"""Binary sensors of the video bus: intercom parts and NVR channel detections (API 1.26)."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from homeassistant.components.binary_sensor import (
    BinarySensorDeviceClass,
    BinarySensorEntity,
    BinarySensorEntityDescription,
)
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from ._entity_helpers import SinumDeviceAvailableMixin
from ._video_helpers import (
    VTYPE_INTERCOM,
    VTYPE_INTERCOM_MOTION,
    VTYPE_INTERCOM_TWO_STATE,
    VTYPE_NVR_CAMERA,
    video_device_info,
)
from .coordinator import SinumCoordinator


@dataclass(frozen=True, kw_only=True)
class SinumVideoBinaryDescription(BinarySensorEntityDescription):
    """``field`` of the device; with ``present`` the sensor is on while the field is not null."""

    field: str
    present: bool = False


_INTERCOM_SENSORS: dict[str, tuple[SinumVideoBinaryDescription, ...]] = {
    VTYPE_INTERCOM_TWO_STATE: (
        SinumVideoBinaryDescription(key="input", field="state", translation_key="video_input"),
    ),
    VTYPE_INTERCOM_MOTION: (
        SinumVideoBinaryDescription(
            key="motion", field="motion_detected", device_class=BinarySensorDeviceClass.MOTION
        ),
    ),
    # webrtc_offer is set for 30 s while somebody is calling
    VTYPE_INTERCOM: (
        SinumVideoBinaryDescription(
            key="call", field="webrtc_offer", present=True, translation_key="intercom_call"
        ),
    ),
}

# detection (Nvr.DetectionEventType) -> (field of the NVR channel, device class)
_NVR_DETECTIONS: dict[str, tuple[str, BinarySensorDeviceClass | None]] = {
    "motion": ("motion_detected", BinarySensorDeviceClass.MOTION),
    "human": ("human_detected", BinarySensorDeviceClass.OCCUPANCY),
    "vehicle": ("vehicle_detected", None),
    "line_crossing": ("line_crossing_detected", None),
    "intrusion": ("intrusion_detected", None),
    "region_enter": ("region_enter_detected", None),
    "region_exit": ("region_exit_detected", None),
    "video_tamper": ("tamper_detected", BinarySensorDeviceClass.TAMPER),
    "alarm_in": ("alarm_input", None),
    "face": ("face_detected", None),
    "plate": ("plate_detected", None),
}


def _nvr_description(detection: str) -> SinumVideoBinaryDescription | None:
    field, device_class = _NVR_DETECTIONS.get(detection, (None, None))
    if field is None:
        return None
    return SinumVideoBinaryDescription(
        key=f"detection_{detection}",
        field=field,
        device_class=device_class,
        translation_key=None if device_class else f"nvr_detection_{detection}",
    )


def _nvr_descriptions(device: dict[str, Any]) -> list[SinumVideoBinaryDescription]:
    """One sensor per detection the recorder reports for this channel."""
    found = map(_nvr_description, device.get("supported_detections") or [])
    return [description for description in found if description is not None]


class SinumVideoBinarySensor(
    SinumDeviceAvailableMixin, CoordinatorEntity[SinumCoordinator], BinarySensorEntity
):
    _attr_has_entity_name = True
    entity_description: SinumVideoBinaryDescription

    def __init__(
        self,
        coordinator: SinumCoordinator,
        device_id: int,
        entry_id: str,
        description: SinumVideoBinaryDescription,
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
    def is_on(self) -> bool | None:
        description = self.entity_description
        value = self._device.get(description.field)
        if description.present:
            return value is not None
        return None if value is None else bool(value)


def build_video_binary_sensors(
    coordinator: SinumCoordinator, entry_id: str
) -> list[SinumVideoBinarySensor]:
    entities: list[SinumVideoBinarySensor] = []
    for device_id, device in coordinator.video_devices.items():
        kind = str(device.get("type"))
        descriptions = (
            _nvr_descriptions(device)
            if kind == VTYPE_NVR_CAMERA
            else list(_INTERCOM_SENSORS.get(kind, ()))
        )
        entities.extend(
            SinumVideoBinarySensor(coordinator, device_id, entry_id, d) for d in descriptions
        )
    return entities
