from __future__ import annotations

from dataclasses import dataclass, replace
from typing import Any, cast

from homeassistant.components.binary_sensor import (
    BinarySensorDeviceClass,
    BinarySensorEntity,
    BinarySensorEntityDescription,
)
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from . import SinumConfigEntry
from ._bus_registry import CDM_BUS, bus_label, bus_store
from .binary_sensor_ocpp import build_ocpp_binary_sensors
from .binary_sensor_parent import SinumParentErrorSensor, SinumParentOnlineSensor  # noqa: F401
from .binary_sensor_video import build_video_binary_sensors
from .const import (
    DOMAIN,
    LTYPE_FLOOD_SENSOR,
    LTYPE_OPENING_SENSOR,
    LTYPE_SMOKE_SENSOR,
    LTYPE_TWO_STATE_INPUT_SENSOR,
    MANUFACTURER,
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
from .coordinator import (
    SinumCoordinator,
    SinumDeviceAvailableMixin,
    via_device_for,
)

PARALLEL_UPDATES = 0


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


def _fan_coil_gear_active(d: dict[str, Any], gear: str) -> bool | None:
    if gear in d and isinstance(d[gear], dict):
        return bool(d[gear].get("state", False))
    return None


def _needs_target_reached(
    desc: SinumBinarySensorDescription | None, dev_type: str, device: dict
) -> bool:
    return bool(
        desc and dev_type == WTYPE_TEMPERATURE_REGULATOR and "target_temperature_reached" in device
    )


def _add_sensors_for_bus(
    store: dict[int, dict],
    type_map: dict[str, SinumBinarySensorDescription],
    target_reached_desc: SinumBinarySensorDescription | None,
    coordinator: SinumCoordinator,
    entities: list[BinarySensorEntity],
    entry_id: str,
) -> None:
    for device_id, device in store.items():
        dev_type = device.get("type", "")
        if description := type_map.get(dev_type):
            entities.append(SinumBinarySensor(coordinator, device_id, description, entry_id))
        if _needs_target_reached(target_reached_desc, dev_type, device):
            entities.append(
                SinumBinarySensor(
                    coordinator,
                    device_id,
                    cast(SinumBinarySensorDescription, target_reached_desc),
                    entry_id,
                )
            )


def _add_bus_binary_sensors(
    coordinator: SinumCoordinator,
    entities: list[BinarySensorEntity],
    entry_id: str,
) -> None:
    _add_sensors_for_bus(
        coordinator.wtp_devices,
        _WTP_TYPE_TO_DESCRIPTION,
        _TARGET_REACHED_WTP,
        coordinator,
        entities,
        entry_id,
    )
    _add_sensors_for_bus(
        coordinator.sbus_devices,
        _SBUS_TYPE_TO_DESCRIPTION,
        _TARGET_REACHED_SBUS,
        coordinator,
        entities,
        entry_id,
    )
    _add_sensors_for_bus(
        coordinator.cdm_devices,
        _CDM_TYPE_TO_DESCRIPTION,
        _TARGET_REACHED_CDM,
        coordinator,
        entities,
        entry_id,
    )
    _add_sensors_for_bus(
        coordinator.lora_devices,
        _LORA_TYPE_TO_DESCRIPTION,
        None,
        coordinator,
        entities,
        entry_id,
    )


def _add_cdm_flag_sensors(
    coordinator: SinumCoordinator,
    entities: list[BinarySensorEntity],
    entry_id: str,
) -> None:
    for device_id, device in coordinator.cdm_devices.items():
        for description in _CDM_FLAG_SENSORS.get(device.get("type", ""), ()):
            if description.state_key in device:
                entities.append(SinumBinarySensor(coordinator, device_id, description, entry_id))


def _add_parent_binary_sensors(
    coordinator: SinumCoordinator,
    entities: list[BinarySensorEntity],
    entry_id: str,
) -> None:
    for parent in coordinator.parent_devices:
        entities.append(SinumParentOnlineSensor(coordinator, parent, entry_id))
        if parent.get("has_messages") is not None:
            entities.append(SinumParentErrorSensor(coordinator, parent, entry_id))


async def async_setup_entry(
    hass: HomeAssistant,
    entry: SinumConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    coordinator: SinumCoordinator = entry.runtime_data
    entities: list[BinarySensorEntity] = []
    _add_bus_binary_sensors(coordinator, entities, entry.entry_id)
    _add_cdm_flag_sensors(coordinator, entities, entry.entry_id)
    _add_parent_binary_sensors(coordinator, entities, entry.entry_id)
    entities.extend(build_ocpp_binary_sensors(coordinator, entry.entry_id))
    entities.extend(build_video_binary_sensors(coordinator, entry.entry_id))
    async_add_entities(entities)


class SinumBinarySensor(
    SinumDeviceAvailableMixin, CoordinatorEntity[SinumCoordinator], BinarySensorEntity
):
    _attr_has_entity_name = True
    entity_description: SinumBinarySensorDescription

    def __init__(
        self,
        coordinator: SinumCoordinator,
        device_id: int,
        description: SinumBinarySensorDescription,
        entry_id: str,
    ) -> None:
        super().__init__(coordinator)
        self._device_id = device_id
        self._source = description.source
        self.entity_description = description
        self._attr_unique_id = f"{entry_id}_{self._source}_{device_id}_{description.key}"
        device = self._get_device_dict(coordinator)
        label = device.get("_device_name") or device.get("name", str(device_id))
        via = via_device_for(device, entry_id)
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, f"{entry_id}_{self._source}_{device_id}")},
            name=label,
            manufacturer=MANUFACTURER,
            model=device.get("_parent_model")
            or f"Sinum {bus_label(self._source)} {description.wtp_type.replace('_', ' ').title()}",
            sw_version=device.get("software_version"),
            serial_number=device.get("eui"),
            suggested_area=device.get("_area") or None,
            via_device=via,
        )

    def _get_device_dict(self, coordinator: SinumCoordinator) -> dict[str, Any]:
        store = bus_store(coordinator, self._source)
        if store is None:
            return {}
        return store.get(self._device_id, {})

    @property
    def _device(self) -> dict[str, Any]:
        return self._get_device_dict(self.coordinator)

    @property
    def is_on(self) -> bool | None:
        state_key = self.entity_description.state_key
        state = self._device.get(state_key)
        if state is None and state_key == "state":
            state = self._device.get("status")
        if state is None:
            return None
        return str(state).lower() in self.entity_description.on_states

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        d = self._device
        attrs: dict[str, Any] = {}
        for gear in ("gear_1", "gear_2", "gear_3"):
            value = _fan_coil_gear_active(d, gear)
            if value is not None:
                attrs[f"{gear}_active"] = value
        if "hotel_mode" in d:
            attrs["hotel_mode"] = d["hotel_mode"]
        return attrs
