"""The coordinator behind the weather, energy and Energy Center sensors, without a full boot."""

from __future__ import annotations

import asyncio
import logging
from unittest.mock import AsyncMock, MagicMock

import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.sinum._polled_endpoints import (
    SinumPolledEndpoints,
    SinumPolledSensor,
    probe_endpoints,
)
from custom_components.sinum._sensor_optional import _polled_endpoints
from custom_components.sinum.api import (
    SinumAuthError,
    SinumConnectionError,
    SinumNotSupportedError,
)
from custom_components.sinum.const import DOMAIN
from custom_components.sinum.sensor_energy_center import SinumEnergyStorageStatusSensor

WEATHER = {"temperature": 21}
ENERGY = {"total": 5}


def _polled(hass, getters):
    return SinumPolledEndpoints(hass, None, getters, {"weather": WEATHER, "energy": ENERGY})


async def _refresh_for(polled, *endpoints):
    unsubscribe = [polled.async_add_listener(lambda: None, endpoint) for endpoint in endpoints]
    await polled.async_refresh()
    for unsub in unsubscribe:
        unsub()


async def test_probe_leaves_out_the_endpoints_the_hub_does_not_answer():
    answers = await probe_endpoints(
        {
            "weather": AsyncMock(return_value=WEATHER),
            "energy": AsyncMock(side_effect=SinumNotSupportedError("404")),
            "storage": AsyncMock(side_effect=SinumConnectionError("timeout")),
        }
    )

    assert answers == {"weather": WEATHER}


async def test_the_coordinator_belongs_to_the_hub_entry(hass):
    coordinator = MagicMock()
    coordinator.hass = hass
    coordinator.config_entry = MockConfigEntry(domain=DOMAIN)
    coordinator.client = AsyncMock()

    polled = await _polled_endpoints(coordinator)

    assert polled.config_entry is coordinator.config_entry


def test_a_sensor_listens_for_its_own_endpoint(hass):
    sensor = SinumPolledSensor(_polled(hass, {}), "storage")

    assert sensor.coordinator_context == "storage"


async def test_only_endpoints_with_a_listening_sensor_are_read(hass):
    weather = AsyncMock(return_value=WEATHER)
    energy = AsyncMock(return_value=ENERGY)
    polled = _polled(hass, {"weather": weather, "energy": energy})

    await _refresh_for(polled, "weather")

    assert weather.await_count == 1
    assert energy.await_count == 0


async def test_endpoints_are_read_one_after_another(hass):
    order: list[str] = []

    def _getter(name):
        async def read():
            order.append(f"{name} start")
            await asyncio.sleep(0)
            order.append(f"{name} end")
            return {}

        return read

    polled = _polled(hass, {"weather": _getter("weather"), "energy": _getter("energy")})

    await _refresh_for(polled, "weather", "energy")

    assert order == ["weather start", "weather end", "energy start", "energy end"]


async def test_a_sensor_shows_the_latest_answer_after_a_refresh(hass):
    storage = AsyncMock(return_value={"status": "charging"})
    polled = SinumPolledEndpoints(hass, None, {"storage": storage}, {"storage": {"status": "idle"}})
    sensor = SinumEnergyStorageStatusSensor(polled, "st1")
    assert sensor.native_value == "idle"

    await _refresh_for(polled, "storage")

    assert sensor.native_value == "charging"


@pytest.mark.parametrize(
    "error",
    [
        SinumAuthError("hub said no"),
        SinumConnectionError("hub said no"),
        SinumNotSupportedError("hub said no"),
    ],
)
async def test_a_hub_error_keeps_the_last_answer_with_a_warning(hass, caplog, error):
    weather = AsyncMock(side_effect=error)
    energy = AsyncMock(return_value={"total": 6})
    polled = _polled(hass, {"weather": weather, "energy": energy})

    with caplog.at_level(logging.WARNING):
        await _refresh_for(polled, "weather", "energy")

    assert polled.last_update_success
    assert polled.data == {"weather": WEATHER, "energy": {"total": 6}}
    assert "Could not update Sinum weather, keeping the last value: hub said no" in caplog.text


async def test_an_unexpected_error_keeps_the_last_answer_and_is_logged(hass, caplog):
    weather = AsyncMock(side_effect=KeyError("temperature"))
    polled = _polled(hass, {"weather": weather})

    await _refresh_for(polled, "weather")

    assert polled.last_update_success
    assert polled.data["weather"] == WEATHER
    assert "Unexpected error updating Sinum weather, keeping the last value" in caplog.text


async def test_every_polled_sensor_listens_to_an_endpoint_named_in_const(hass):
    # The endpoint name is also the sensor's coordinator context: a sensor whose context is not
    # one of the read endpoints is never refreshed and keeps its setup value without a log line.
    from datetime import timedelta

    from custom_components.sinum import const
    from custom_components.sinum._sensor_optional import _add_optional_sensors
    from custom_components.sinum.sensor_energy_center import ENERGY_SENSORS
    from custom_components.sinum.sensor_weather import WEATHER_SENSORS

    coordinator = MagicMock()
    coordinator.hass = hass
    coordinator.config_entry = MockConfigEntry(domain=DOMAIN)
    coordinator.hub_info = {}
    client = coordinator.client = AsyncMock()
    client.get_weather.return_value = {d.api_key: 1 for d in WEATHER_SENSORS}
    client.get_energy.return_value = {d.api_key: 1 for d in ENERGY_SENSORS}
    client.get_energy_center_summary.side_effect = SinumNotSupportedError("404")
    for name in ("flow_monitor", "consumption", "production", "storage"):
        getattr(client, f"get_energy_center_{name}").return_value = {}
    entities: list = []

    await _add_optional_sensors(coordinator, entities, "e1")

    assert {e._endpoint for e in entities if isinstance(e, SinumPolledSensor)} == {
        const.POLLED_WEATHER,
        const.POLLED_ENERGY,
        const.POLLED_FLOW_MONITOR,
        const.POLLED_CONSUMPTION,
        const.POLLED_PRODUCTION,
        const.POLLED_STORAGE,
    }
    assert timedelta(seconds=30) == const.POLLED_ENDPOINTS_INTERVAL
