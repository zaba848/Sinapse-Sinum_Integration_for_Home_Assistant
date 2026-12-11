"""Air conditioner climate entity of custom device modules.

The module reports ``state`` (on or off) and ``mode`` separately, so switching off keeps the mode
and switching to a mode turns the unit on. ``eco`` and ``ion`` have no Home Assistant counterpart:
they stay readable in the ``mode`` attribute but are not offered as HVAC modes.
"""

from __future__ import annotations

from typing import Any

from homeassistant.components.climate import ClimateEntity, ClimateEntityFeature, HVACMode
from homeassistant.const import UnitOfTemperature
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from ._bus_registry import CDM_BUS, bus_label
from ._climate_bus_mixin import _BusClimateMixin
from ._entity_helpers import SinumDeviceAvailableMixin, via_device_for
from .const import DOMAIN, MANUFACTURER, WTYPE_AIR_CONDITIONER
from .coordinator import SinumCoordinator

_MODE_TO_HVAC: dict[str, HVACMode] = {
    "automatic": HVACMode.HEAT_COOL,
    "cooling": HVACMode.COOL,
    "heating": HVACMode.HEAT,
    "fan": HVACMode.FAN_ONLY,
    "drying": HVACMode.DRY,
}
_HVAC_TO_MODE: dict[HVACMode, str] = {v: k for k, v in _MODE_TO_HVAC.items()}

# Feature switched on when the device lists the matching choices.
_CHOICE_FEATURES: tuple[tuple[str, ClimateEntityFeature], ...] = (
    ("available_fan_speeds", ClimateEntityFeature.FAN_MODE),
    ("vertical_swing_available_states", ClimateEntityFeature.SWING_MODE),
    ("horizontal_swing_available_states", ClimateEntityFeature.SWING_HORIZONTAL_MODE),
)


def _features(device: dict[str, Any]) -> ClimateEntityFeature:
    features = (
        ClimateEntityFeature.TARGET_TEMPERATURE
        | ClimateEntityFeature.TURN_ON
        | ClimateEntityFeature.TURN_OFF
    )
    for key, feature in _CHOICE_FEATURES:
        if device.get(key):
            features |= feature
    return features


def add_air_conditioners(
    coordinator: SinumCoordinator, entities: list[ClimateEntity], entry_id: str
) -> None:
    entities.extend(
        SinumAirConditionerClimate(coordinator, device_id, entry_id)
        for device_id, device in coordinator.cdm_devices.items()
        if device.get("type") == WTYPE_AIR_CONDITIONER
    )


class SinumAirConditionerClimate(
    _BusClimateMixin,
    SinumDeviceAvailableMixin,
    CoordinatorEntity[SinumCoordinator],
    ClimateEntity,
):
    """Air conditioner module: mode, setpoint, fan speed and swing."""

    _attr_has_entity_name = True
    _attr_name = None
    _attr_translation_key = "air_conditioner"
    _attr_temperature_unit = UnitOfTemperature.CELSIUS
    # Home Assistant 2024.12 would add turn_on/turn_off on its own and log a bug-report request.
    _enable_turn_on_off_backwards_compatibility = False
    _attr_icon = "mdi:air-conditioner"
    _current_temperature_key = "room_temperature"

    def __init__(self, coordinator: SinumCoordinator, device_id: int, entry_id: str) -> None:
        super().__init__(coordinator)
        self._device_id = device_id
        self._bus = CDM_BUS
        self._attr_unique_id = f"{entry_id}_{CDM_BUS}_{device_id}"
        device = self._device
        self._attr_supported_features = _features(device)
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, f"{entry_id}_{CDM_BUS}_{device_id}")},
            name=device.get("_device_name") or device.get("name", str(device_id)),
            manufacturer=MANUFACTURER,
            model=device.get("_parent_model") or f"Sinum {bus_label(CDM_BUS)} Air Conditioner",
            sw_version=device.get("software_version"),
            suggested_area=device.get("_area") or None,
            via_device=via_device_for(device, entry_id),
        )

    @property
    def target_temperature_step(self) -> float:
        return self._device.get("precision", 5) / 10

    @property
    def hvac_mode(self) -> HVACMode | None:
        device = self._device
        if not device.get("state", True) or device.get("mode") == "off":
            return HVACMode.OFF
        return _MODE_TO_HVAC.get(device.get("mode", ""))

    @property
    def hvac_modes(self) -> list[HVACMode]:
        declared = self._device.get("available_modes", [])
        return [HVACMode.OFF, *(_MODE_TO_HVAC[m] for m in declared if m in _MODE_TO_HVAC)]

    @property
    def fan_modes(self) -> list[str]:
        return list(self._device.get("available_fan_speeds", []))

    @property
    def fan_mode(self) -> str | None:
        return self._device.get("fan_speed")

    @property
    def swing_modes(self) -> list[str]:
        return list(self._device.get("vertical_swing_available_states", []))

    @property
    def swing_mode(self) -> str | None:
        return self._device.get("vertical_swing_state")

    @property
    def swing_horizontal_modes(self) -> list[str]:
        return list(self._device.get("horizontal_swing_available_states", []))

    @property
    def swing_horizontal_mode(self) -> str | None:
        return self._device.get("horizontal_swing_state")

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        return {"mode": self._device.get("mode")}

    async def _write(self, payload: dict[str, Any], failure: str) -> None:
        try:
            updated = await self._patch(payload)
        except Exception as err:
            raise HomeAssistantError(f"{failure}: {err}") from err
        if updated:
            self._device.update(updated)
        self.async_write_ha_state()

    async def _write_choice(self, key: str, value: str, choices_key: str, failure: str) -> None:
        if value not in self._device.get(choices_key, []):
            raise HomeAssistantError(f"{failure}: {value} is not offered by this device")
        await self._write({key: value}, failure)

    async def async_turn_on(self) -> None:
        await self._write({"state": True}, "Cannot turn on")

    async def async_turn_off(self) -> None:
        await self._write({"state": False}, "Cannot turn off")

    async def async_set_hvac_mode(self, hvac_mode: HVACMode) -> None:
        if hvac_mode == HVACMode.OFF:
            await self.async_turn_off()
            return
        mode = _HVAC_TO_MODE.get(hvac_mode)
        if mode is None:
            raise HomeAssistantError(f"Cannot set HVAC mode: {hvac_mode} is not supported")
        await self._write({"state": True, "mode": mode}, "Cannot set HVAC mode")

    async def async_set_fan_mode(self, fan_mode: str) -> None:
        await self._write_choice(
            "fan_speed", fan_mode, "available_fan_speeds", "Cannot set fan speed"
        )

    async def async_set_swing_mode(self, swing_mode: str) -> None:
        await self._write_choice(
            "vertical_swing_state",
            swing_mode,
            "vertical_swing_available_states",
            "Cannot set swing",
        )

    async def async_set_swing_horizontal_mode(self, swing_horizontal_mode: str) -> None:
        await self._write_choice(
            "horizontal_swing_state",
            swing_horizontal_mode,
            "horizontal_swing_available_states",
            "Cannot set horizontal swing",
        )
