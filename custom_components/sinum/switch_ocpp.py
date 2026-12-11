"""Switch entities for OCPP car chargers (bus ``ocpp``, Sinum API 1.26).

Charging is started and stopped with the documented ``start_charge`` / ``stop_charge``
commands. ``auto_charge`` (start charging as soon as a vehicle is connected) is a setting of
the charge point, the charger's parent device.
"""

from __future__ import annotations

from typing import Any

from homeassistant.components.switch import SwitchEntity
from homeassistant.const import EntityCategory
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from ._entity_helpers import SinumDeviceAvailableMixin
from ._ocpp_helpers import car_chargers, charge_point, ocpp_command_method, ocpp_device_info
from .const import OCPP_STATUS_CHARGING
from .coordinator import SinumCoordinator


class _OcppSwitch(SinumDeviceAvailableMixin, CoordinatorEntity[SinumCoordinator], SwitchEntity):
    _attr_has_entity_name = True

    def __init__(
        self, coordinator: SinumCoordinator, device_id: int, entry_id: str, key: str
    ) -> None:
        super().__init__(coordinator)
        self._device_id = device_id
        self._attr_unique_id = f"{entry_id}_ocpp_{device_id}_{key}"
        self._attr_device_info = ocpp_device_info(coordinator, device_id, entry_id)

    @property
    def _device(self) -> dict[str, Any]:
        return self.coordinator.ocpp_devices.get(self._device_id, {})


class SinumOcppChargingSwitch(_OcppSwitch):
    """On while the charger is charging; on / off start / stop the charge."""

    _attr_translation_key = "ocpp_charging"
    _attr_icon = "mdi:ev-station"

    def __init__(self, coordinator: SinumCoordinator, device_id: int, entry_id: str) -> None:
        super().__init__(coordinator, device_id, entry_id, "charging")

    @property
    def is_on(self) -> bool | None:
        status = self._device.get("connector_status")
        if status is None:
            return None
        return status == OCPP_STATUS_CHARGING

    async def _command(self, command: str, err_msg: str) -> None:
        try:
            updated = await ocpp_command_method(self.coordinator)(self._device_id, command, None)
        except Exception as err:
            raise HomeAssistantError(f"{err_msg}: {err}") from err
        device = self.coordinator.ocpp_devices.get(self._device_id)
        if device is not None:
            device.update(updated)
        self.async_write_ha_state()

    async def async_turn_on(self, **kwargs: Any) -> None:
        await self._command("start_charge", "Cannot start charging")

    async def async_turn_off(self, **kwargs: Any) -> None:
        await self._command("stop_charge", "Cannot stop charging")


class SinumOcppAutoChargeSwitch(_OcppSwitch):
    """Charge point setting: start charging automatically when a vehicle is connected."""

    _attr_translation_key = "ocpp_auto_charge"
    _attr_entity_category = EntityCategory.CONFIG
    _attr_icon = "mdi:flash-auto"

    def __init__(self, coordinator: SinumCoordinator, device_id: int, entry_id: str) -> None:
        super().__init__(coordinator, device_id, entry_id, "auto_charge")

    @property
    def _charge_point(self) -> dict[str, Any] | None:
        return charge_point(self.coordinator, self._device)

    @property
    def available(self) -> bool:
        return super().available and self._charge_point is not None

    @property
    def is_on(self) -> bool | None:
        point = self._charge_point
        return None if point is None else bool(point.get("auto_charge"))

    async def _set(self, value: bool, err_msg: str) -> None:
        point = self._charge_point
        if point is None:
            raise HomeAssistantError(f"{err_msg}: charge point not found")
        try:
            updated = await self.coordinator.client.patch_ocpp_parent(
                point["id"], {"auto_charge": value}
            )
        except Exception as err:
            raise HomeAssistantError(f"{err_msg}: {err}") from err
        point.update(updated)
        self.async_write_ha_state()

    async def async_turn_on(self, **kwargs: Any) -> None:
        await self._set(True, "Cannot enable auto charge")

    async def async_turn_off(self, **kwargs: Any) -> None:
        await self._set(False, "Cannot disable auto charge")


def build_ocpp_switches(coordinator: SinumCoordinator, entry_id: str) -> list[_OcppSwitch]:
    entities: list[_OcppSwitch] = []
    for device_id, device in car_chargers(coordinator):
        entities.append(SinumOcppChargingSwitch(coordinator, device_id, entry_id))
        point = charge_point(coordinator, device)
        if point is not None and "auto_charge" in point:
            entities.append(SinumOcppAutoChargeSwitch(coordinator, device_id, entry_id))
    return entities
