"""Sensor entities for OCPP car chargers (bus ``ocpp``, Sinum API 1.26).

Units in the API: power in mW, voltage in mV, current in mA, energy in Wh,
temperature in 0.1 °C, state of charge in %.
"""

from __future__ import annotations

from typing import Any

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorStateClass,
)
from homeassistant.const import (
    PERCENTAGE,
    EntityCategory,
    UnitOfElectricCurrent,
    UnitOfElectricPotential,
    UnitOfEnergy,
    UnitOfPower,
    UnitOfTemperature,
)
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from ._entity_helpers import SinumDeviceAvailableMixin
from ._ocpp_helpers import car_chargers, ocpp_device_info
from .const import OCPP_CONNECTOR_STATUSES
from .coordinator import SinumCoordinator
from .sensor_modbus import _scaled_native_value
from .sensor_modbus_descriptions import SinumModbusSensorDescription

_MILLI = 0.001


def _phase_descriptions(phase: int) -> tuple[SinumModbusSensorDescription, ...]:
    """Power, voltage and current of one phase; only the first phase is enabled by default."""
    enabled = phase == 1
    prefix = f"phase_{phase}"
    return (
        SinumModbusSensorDescription(
            key=f"{prefix}_power",
            field_path=f"{prefix}.active_power",
            scale=_MILLI,
            device_class=SensorDeviceClass.POWER,
            state_class=SensorStateClass.MEASUREMENT,
            native_unit_of_measurement=UnitOfPower.WATT,
            suggested_display_precision=0,
            entity_category=EntityCategory.DIAGNOSTIC,
            entity_registry_enabled_default=enabled,
            translation_key=f"ocpp_{prefix}_power",
        ),
        SinumModbusSensorDescription(
            key=f"{prefix}_voltage",
            field_path=f"{prefix}.voltage",
            scale=_MILLI,
            device_class=SensorDeviceClass.VOLTAGE,
            state_class=SensorStateClass.MEASUREMENT,
            native_unit_of_measurement=UnitOfElectricPotential.VOLT,
            suggested_display_precision=0,
            entity_category=EntityCategory.DIAGNOSTIC,
            entity_registry_enabled_default=enabled,
            translation_key=f"ocpp_{prefix}_voltage",
        ),
        SinumModbusSensorDescription(
            key=f"{prefix}_current",
            field_path=f"{prefix}.current",
            scale=_MILLI,
            device_class=SensorDeviceClass.CURRENT,
            state_class=SensorStateClass.MEASUREMENT,
            native_unit_of_measurement=UnitOfElectricCurrent.AMPERE,
            suggested_display_precision=1,
            entity_category=EntityCategory.DIAGNOSTIC,
            entity_registry_enabled_default=enabled,
            translation_key=f"ocpp_{prefix}_current",
        ),
    )


OCPP_SENSORS: tuple[SinumModbusSensorDescription, ...] = (
    SinumModbusSensorDescription(
        key="connector_status",
        field_path="connector_status",
        device_class=SensorDeviceClass.ENUM,
        options=OCPP_CONNECTOR_STATUSES,
        translation_key="connector_status",
    ),
    SinumModbusSensorDescription(
        key="charge_power",
        field_path="charge_power",
        scale=_MILLI,
        device_class=SensorDeviceClass.POWER,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=UnitOfPower.WATT,
        suggested_display_precision=0,
        translation_key="charge_power",
    ),
    SinumModbusSensorDescription(
        key="soc",
        field_path="soc",
        device_class=SensorDeviceClass.BATTERY,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=PERCENTAGE,
        translation_key="ev_soc",
    ),
    SinumModbusSensorDescription(
        key="temperature",
        field_path="temperature",
        scale=0.1,
        device_class=SensorDeviceClass.TEMPERATURE,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=UnitOfTemperature.CELSIUS,
        suggested_display_precision=1,
        entity_category=EntityCategory.DIAGNOSTIC,
        translation_key="charger_temperature",
    ),
    SinumModbusSensorDescription(
        key="energy_charged_total",
        field_path="energy_charged_total",
        device_class=SensorDeviceClass.ENERGY,
        state_class=SensorStateClass.TOTAL_INCREASING,
        native_unit_of_measurement=UnitOfEnergy.WATT_HOUR,
        suggested_display_precision=0,
        translation_key="energy_charged_total",
    ),
    SinumModbusSensorDescription(
        key="energy_charged_today",
        field_path="energy_charged_today",
        device_class=SensorDeviceClass.ENERGY,
        state_class=SensorStateClass.TOTAL_INCREASING,
        native_unit_of_measurement=UnitOfEnergy.WATT_HOUR,
        suggested_display_precision=0,
        translation_key="energy_charged_today",
    ),
    *_phase_descriptions(1),
    *_phase_descriptions(2),
    *_phase_descriptions(3),
)


class SinumOcppSensor(SinumDeviceAvailableMixin, CoordinatorEntity[SinumCoordinator], SensorEntity):
    """One field of an OCPP car charger."""

    _attr_has_entity_name = True
    entity_description: SinumModbusSensorDescription

    def __init__(
        self,
        coordinator: SinumCoordinator,
        device_id: int,
        entry_id: str,
        description: SinumModbusSensorDescription,
    ) -> None:
        super().__init__(coordinator)
        self.entity_description = description
        self._device_id = device_id
        self._attr_unique_id = f"{entry_id}_ocpp_{device_id}_{description.key}"
        self._attr_device_info = ocpp_device_info(coordinator, device_id, entry_id)

    @property
    def _device(self) -> dict[str, Any]:
        return self.coordinator.ocpp_devices.get(self._device_id, {})

    @property
    def native_value(self) -> float | int | str | None:
        value = _scaled_native_value(self._device, self.entity_description)
        options = self.entity_description.options
        if options and value not in options:
            return None  # a status this version does not know: unknown, not an exception
        return value


def build_ocpp_sensor_entities(
    coordinator: SinumCoordinator, entry_id: str
) -> list[SinumOcppSensor]:
    """Sensors for every field the charger reports (a single-phase charger has no phase_2/3)."""
    return [
        SinumOcppSensor(coordinator, device_id, entry_id, description)
        for device_id, device in car_chargers(coordinator)
        for description in OCPP_SENSORS
        if description.field_path.split(".")[0] in device
    ]
