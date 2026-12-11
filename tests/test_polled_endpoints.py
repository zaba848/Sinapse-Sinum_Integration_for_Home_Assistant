"""Weather, energy and Energy Center sensors read their endpoints through one coordinator.

Each of these 19 sensors used to fetch its endpoint by itself every 30 s: eight weather sensors made eight
requests to the same endpoint, five storage sensors five. They queued behind the main refresh on the client's
two request slots, so Home Assistant warned "Update of sensor... is taking over 10 seconds".
"""

from __future__ import annotations

import asyncio
from datetime import timedelta

import pytest
from homeassistant.const import STATE_UNAVAILABLE
from homeassistant.helpers import entity_registry as er
from homeassistant.util import dt as dt_util
from pytest_homeassistant_custom_component.common import async_fire_time_changed

from custom_components.sinum.api import SinumConnectionError
from tests.test_full_platform_setup import _build_entry, _setup

pytestmark = [
    pytest.mark.slow,
    pytest.mark.filterwarnings(
        "ignore:coroutine 'AsyncMockMixin._execute_mock_call' was never awaited:RuntimeWarning"
    ),
]

ENTRY_ID = "polled_entry"
ENDPOINTS = (
    "get_weather",
    "get_energy",
    "get_energy_center_flow_monitor",
    "get_energy_center_consumption",
    "get_energy_center_production",
    "get_energy_center_storage",
)


def _later(seconds: int):
    return dt_util.utcnow() + timedelta(seconds=seconds)


async def _boot(hass, mock_client):
    entry = _build_entry(entry_id=ENTRY_ID)
    await _setup(hass, entry, mock_client)
    for name in ENDPOINTS:
        getattr(mock_client, name).reset_mock()
    return entry


async def test_each_endpoint_is_read_once_per_cycle(hass, enable_custom_integrations, mock_client):
    await _boot(hass, mock_client)

    async_fire_time_changed(hass, _later(31))
    await hass.async_block_till_done(wait_background_tasks=True)

    assert {name: getattr(mock_client, name).await_count for name in ENDPOINTS} == dict.fromkeys(
        ENDPOINTS, 1
    )


async def test_a_slow_endpoint_neither_warns_nor_overlaps(
    hass, enable_custom_integrations, mock_client, caplog
):
    await _boot(hass, mock_client)
    weather = await mock_client.get_weather()
    release = asyncio.Event()

    async def slow_weather():
        await release.wait()
        return weather

    mock_client.get_weather.reset_mock()
    mock_client.get_weather.side_effect = slow_weather

    for seconds in (31, 42, 62):
        async_fire_time_changed(hass, _later(seconds))
        for _ in range(5):
            await asyncio.sleep(0)
    release.set()
    await hass.async_block_till_done(wait_background_tasks=True)

    assert "taking over 10 seconds" not in caplog.text
    assert mock_client.get_weather.await_count == 1


async def test_an_endpoint_error_keeps_the_last_value(
    hass, enable_custom_integrations, mock_client
):
    await _boot(hass, mock_client)
    entity_id = er.async_get(hass).async_get_entity_id(
        "sensor", "sinum", f"{ENTRY_ID}_weather_weather_temperature"
    )
    before = hass.states.get(entity_id).state

    mock_client.get_weather.side_effect = SinumConnectionError("timeout")
    async_fire_time_changed(hass, _later(31))
    await hass.async_block_till_done(wait_background_tasks=True)

    after = hass.states.get(entity_id).state
    assert after == before
    assert after != STATE_UNAVAILABLE
