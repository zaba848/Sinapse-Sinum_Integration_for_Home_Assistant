"""Binary sensor entity of the WTP, SBUS, LoRa and custom device module buses.

The descriptions (data) live in binary_sensor_bus_descriptions.py.
"""

from __future__ import annotations

from typing import Any, cast

from homeassistant.components.binary_sensor import BinarySensorEntity
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from ._bus_registry import bus_label, bus_store
from ._entity_helpers import SinumDeviceAvailableMixin, via_device_for
from .binary_sensor_bus_descriptions import (
    _CDM_FLAG_SENSORS,
    _CDM_TYPE_TO_DESCRIPTION,
    _LORA_TYPE_TO_DESCRIPTION,
    _SBUS_TYPE_TO_DESCRIPTION,
    _TARGET_REACHED_CDM,
    _TARGET_REACHED_SBUS,
    _TARGET_REACHED_WTP,
    _WTP_TYPE_TO_DESCRIPTION,
    SinumBinarySensorDescription,
)
from .const import DOMAIN, MANUFACTURER, WTYPE_TEMPERATURE_REGULATOR
from .coordinator import SinumCoordinator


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
