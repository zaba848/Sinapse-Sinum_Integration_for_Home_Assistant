"""Weather sensors of the hub (``/api/v1/weather``), read through the polled endpoints coordinator."""

from __future__ import annotations

from homeassistant.components.sensor import SensorDeviceClass, SensorStateClass
from homeassistant.const import (
    DEGREE,
    PERCENTAGE,
    UnitOfIrradiance,
    UnitOfPressure,
    UnitOfSpeed,
    UnitOfTemperature,
)
from homeassistant.helpers.device_registry import DeviceInfo

from ._polled_endpoints import SinumPolledEndpoints, SinumPolledSensor
from .const import DOMAIN, MANUFACTURER, POLLED_WEATHER
from .sensor_bus_descriptions import _SENTINEL_INT16, SinumSensorDescription

# ── Weather sensors ────────────────────────────────────────────────────────────

WEATHER_SENSORS: tuple[SinumSensorDescription, ...] = (
    SinumSensorDescription(
        key="weather_temperature",
        api_key="temperature",
        source="weather",
        device_class=SensorDeviceClass.TEMPERATURE,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=UnitOfTemperature.CELSIUS,
        scale=0.1,
        suggested_display_precision=1,
        translation_key="weather_temperature",
    ),
    SinumSensorDescription(
        key="weather_humidity",
        api_key="humidity",
        source="weather",
        device_class=SensorDeviceClass.HUMIDITY,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=PERCENTAGE,
        scale=0.1,
        suggested_display_precision=0,
        translation_key="weather_humidity",
    ),
    SinumSensorDescription(
        key="weather_pressure",
        api_key="pressure",
        source="weather",
        device_class=SensorDeviceClass.PRESSURE,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=UnitOfPressure.HPA,
        scale=0.1,
        suggested_display_precision=1,
        translation_key="weather_pressure",
    ),
    SinumSensorDescription(
        key="weather_wind_speed",
        api_key="wind_speed",
        source="weather",
        device_class=SensorDeviceClass.WIND_SPEED,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=UnitOfSpeed.KILOMETERS_PER_HOUR,
        scale=0.1,
        suggested_display_precision=1,
        translation_key="weather_wind_speed",
    ),
    SinumSensorDescription(
        key="weather_uv_index",
        api_key="uv_index",
        source="weather",
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement="UV index",
        icon="mdi:sun-wireless",
        translation_key="weather_uv_index",
    ),
    SinumSensorDescription(
        key="weather_solar_irradiance",
        api_key="solar_irradiance",
        source="weather",
        device_class=SensorDeviceClass.IRRADIANCE,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=UnitOfIrradiance.WATTS_PER_SQUARE_METER,
        scale=0.1,
        suggested_display_precision=1,
        translation_key="weather_solar_irradiance",
    ),
    SinumSensorDescription(
        key="weather_cloud_coverage",
        api_key="cloud_coverage",
        source="weather",
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=PERCENTAGE,
        icon="mdi:cloud-percent",
        translation_key="weather_cloud_coverage",
    ),
    SinumSensorDescription(
        key="weather_wind_degrees",
        api_key="wind_degrees",
        source="weather",
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=DEGREE,
        icon="mdi:compass",
        translation_key="weather_wind_degrees",
    ),
)


class SinumWeatherSensor(SinumPolledSensor):
    """Weather from the hub's own weather service, read through the polled endpoints coordinator."""

    _attr_has_entity_name = True
    entity_description: SinumSensorDescription

    def __init__(
        self, polled: SinumPolledEndpoints, description: SinumSensorDescription, entry_id: str
    ) -> None:
        super().__init__(polled, POLLED_WEATHER)
        self.entity_description = description
        self._attr_unique_id = f"{entry_id}_weather_{description.key}"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, f"{entry_id}_weather")},
            name="Sinum Weather",
            manufacturer=MANUFACTURER,
            model="Sinum EH-01 Weather",
        )

    @property
    def native_value(self) -> float | None:
        raw = self._data.get(self.entity_description.api_key)
        if raw is None or raw == _SENTINEL_INT16:
            return None
        return raw * self.entity_description.scale
