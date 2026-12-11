"""Binary sensor descriptions for the WTP, SBUS, LoRa and custom device module buses.

Pure data, no entity classes: SinumBinarySensor in binary_sensor_bus.py reads them.
"""

from __future__ import annotations

from dataclasses import dataclass, replace

from homeassistant.components.binary_sensor import (
    BinarySensorDeviceClass,
    BinarySensorEntityDescription,
)
from homeassistant.const import EntityCategory

from ._bus_registry import CDM_BUS
from .const import (
    LTYPE_FLOOD_SENSOR,
    LTYPE_OPENING_SENSOR,
    LTYPE_SMOKE_SENSOR,
    LTYPE_TWO_STATE_INPUT_SENSOR,
    STYPE_MOTION_SENSOR,
    STYPE_VALVE_PUMP,
    WTYPE_FAN_COIL,
    WTYPE_FLOOD_SENSOR,
    WTYPE_MOTION_SENSOR,
    WTYPE_OPENING_SENSOR,
    WTYPE_SMOKE_SENSOR,
    WTYPE_TEMPERATURE_REGULATOR,
    WTYPE_TWO_STATE_INPUT_SENSOR,
)


@dataclass(frozen=True, kw_only=True)
class SinumBinarySensorDescription(BinarySensorEntityDescription):
    wtp_type: str
    on_states: tuple[str, ...]
    source: str = "wtp"
    state_key: str = "state"


BINARY_SENSOR_TYPES: tuple[SinumBinarySensorDescription, ...] = (
    SinumBinarySensorDescription(
        key="flood",
        wtp_type=WTYPE_FLOOD_SENSOR,
        device_class=BinarySensorDeviceClass.MOISTURE,
        state_key="flood_detected",
        on_states=("true", "wet", "flood", "alarm"),
    ),
    SinumBinarySensorDescription(
        key="motion",
        wtp_type=WTYPE_MOTION_SENSOR,
        device_class=BinarySensorDeviceClass.MOTION,
        state_key="motion_detected",
        on_states=("true", "motion", "detected", "alarm"),
    ),
    SinumBinarySensorDescription(
        key="opening",
        wtp_type=WTYPE_OPENING_SENSOR,
        device_class=BinarySensorDeviceClass.OPENING,
        on_states=("open", "alarm"),
    ),
    SinumBinarySensorDescription(
        key="smoke",
        wtp_type=WTYPE_SMOKE_SENSOR,
        device_class=BinarySensorDeviceClass.SMOKE,
        on_states=("smoke", "alarm"),
    ),
    SinumBinarySensorDescription(
        key="two_state_input",
        wtp_type=WTYPE_TWO_STATE_INPUT_SENSOR,
        device_class=BinarySensorDeviceClass.OPENING,
        on_states=("true", "on", "open", "alarm"),
    ),
    SinumBinarySensorDescription(
        key="valve",
        wtp_type=WTYPE_FAN_COIL,
        device_class=BinarySensorDeviceClass.OPENING,
        state_key="valve_state",
        on_states=("true",),
    ),
)

_WTP_TYPE_TO_DESCRIPTION = {d.wtp_type: d for d in BINARY_SENSOR_TYPES}

SBUS_BINARY_SENSOR_TYPES: tuple[SinumBinarySensorDescription, ...] = (
    SinumBinarySensorDescription(
        key="two_state_input",
        wtp_type=WTYPE_TWO_STATE_INPUT_SENSOR,
        source="sbus",
        device_class=BinarySensorDeviceClass.OPENING,
        on_states=("true", "on", "open", "alarm"),
    ),
    SinumBinarySensorDescription(
        key="motion",
        wtp_type=STYPE_MOTION_SENSOR,
        source="sbus",
        device_class=BinarySensorDeviceClass.MOTION,
        state_key="motion_detected",
        on_states=("true", "motion", "detected", "alarm"),
    ),
    # valve_pump state is hub-managed (read-only) — expose as running binary sensor
    SinumBinarySensorDescription(
        key="pump",
        wtp_type=STYPE_VALVE_PUMP,
        source="sbus",
        device_class=BinarySensorDeviceClass.RUNNING,
        state_key="state",
        on_states=("true",),
    ),
)

_SBUS_TYPE_TO_DESCRIPTION = {d.wtp_type: d for d in SBUS_BINARY_SENSOR_TYPES}

LORA_BINARY_SENSOR_TYPES: tuple[SinumBinarySensorDescription, ...] = (
    SinumBinarySensorDescription(
        key="opening",
        wtp_type=LTYPE_OPENING_SENSOR,
        source="lora",
        device_class=BinarySensorDeviceClass.OPENING,
        on_states=("open", "true", "alarm"),
    ),
    SinumBinarySensorDescription(
        key="flood",
        wtp_type=LTYPE_FLOOD_SENSOR,
        source="lora",
        device_class=BinarySensorDeviceClass.MOISTURE,
        state_key="flood_detected",
        on_states=("true", "wet", "flood", "alarm"),
    ),
    SinumBinarySensorDescription(
        key="smoke",
        wtp_type=LTYPE_SMOKE_SENSOR,
        source="lora",
        device_class=BinarySensorDeviceClass.SMOKE,
        on_states=("smoke", "alarm"),
    ),
    SinumBinarySensorDescription(
        key="two_state_input",
        wtp_type=LTYPE_TWO_STATE_INPUT_SENSOR,
        source="lora",
        device_class=BinarySensorDeviceClass.OPENING,
        on_states=("true", "on", "open", "alarm"),
    ),
)

_LORA_TYPE_TO_DESCRIPTION = {d.wtp_type: d for d in LORA_BINARY_SENSOR_TYPES}

# Custom device module sensors report a plain boolean per type (checked on a lab board).
_CDM_STATE_KEYS = {
    WTYPE_FLOOD_SENSOR: "flood_detected",
    WTYPE_MOTION_SENSOR: "motion_detected",
    WTYPE_OPENING_SENSOR: "open",
    WTYPE_SMOKE_SENSOR: "smoke_detected",
    WTYPE_TWO_STATE_INPUT_SENSOR: "state",
}
_CDM_TYPE_TO_DESCRIPTION = {
    d.wtp_type: replace(
        d, source=CDM_BUS, state_key=_CDM_STATE_KEYS[d.wtp_type], on_states=("true",)
    )
    for d in BINARY_SENSOR_TYPES
    if d.wtp_type in _CDM_STATE_KEYS
}


def _cdm_flag(
    wtp_type: str,
    key: str,
    device_class: BinarySensorDeviceClass | None = None,
    category: EntityCategory | None = None,
) -> SinumBinarySensorDescription:
    return SinumBinarySensorDescription(
        key=key,
        wtp_type=wtp_type,
        source=CDM_BUS,
        device_class=device_class,
        entity_category=category,
        state_key=key,
        on_states=("true",),
        translation_key=key,
    )


# Boolean properties that only module types carry, read from the lab boards.
_CDM_FLAG_SENSORS: dict[str, tuple[SinumBinarySensorDescription, ...]] = {
    "heat_pump": (
        _cdm_flag("heat_pump", "electric_heater_active", BinarySensorDeviceClass.RUNNING),
        _cdm_flag("heat_pump", "enabled", category=EntityCategory.DIAGNOSTIC),
    ),
    "common_dhw_main": (
        _cdm_flag("common_dhw_main", "heat_demand", BinarySensorDeviceClass.RUNNING),
    ),
    "analog_input": (_cdm_flag("analog_input", "value_valid", category=EntityCategory.DIAGNOSTIC),),
}

_TARGET_REACHED_WTP = SinumBinarySensorDescription(
    key="target_reached",
    wtp_type=WTYPE_TEMPERATURE_REGULATOR,
    source="wtp",
    device_class=None,
    state_key="target_temperature_reached",
    on_states=("true",),
    translation_key="target_reached",
)
_TARGET_REACHED_CDM = replace(_TARGET_REACHED_WTP, source=CDM_BUS)
_TARGET_REACHED_SBUS = SinumBinarySensorDescription(
    key="target_reached",
    wtp_type=WTYPE_TEMPERATURE_REGULATOR,
    source="sbus",
    device_class=None,
    state_key="target_temperature_reached",
    on_states=("true",),
    translation_key="target_reached",
)
