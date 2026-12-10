"""The bridge is ensured while a config entry is set up, before the platforms look at the hub."""

from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from custom_components.sinum import async_setup_entry
from custom_components.sinum._config_flow_helpers import _options_schema
from custom_components.sinum.const import CONF_BRIDGE_ENABLED


def _entry(options=None):
    client = MagicMock()
    client.login = AsyncMock()
    coordinator = MagicMock()
    coordinator.async_config_entry_first_refresh = AsyncMock()
    coordinator.client = client
    coordinator.hub_info = {"name": "hub"}
    coordinator.mqtt_bridge = None
    coordinator.data = {}
    entry = MagicMock()
    entry.entry_id = "hub_a"
    entry.title = "hub_a"
    entry.options = options or {}
    entry.data = {"host": "10.0.0.1", "auth_mode": "token", "api_token": "tok"}
    return entry, coordinator, client


async def _setup(hass, entry, coordinator, client, order):
    async def forward(*_a, **_k):
        order.append("platforms")

    with (
        patch("custom_components.sinum.SinumCoordinator", return_value=coordinator),
        patch("custom_components.sinum.SinumClient", return_value=client),
        patch("custom_components.sinum.async_get_clientsession", return_value=MagicMock()),
        patch.object(hass.config_entries, "async_forward_entry_setups", side_effect=forward),
    ):
        await async_setup_entry(hass, entry)


@pytest.mark.asyncio
async def test_bridge_is_ensured_before_the_platforms_and_on_by_default(hass):
    entry, coordinator, client = _entry()
    order: list[str] = []

    async def fake_ensure(coord, enabled):
        order.append(f"bridge:{enabled}")

    with patch("custom_components.sinum.ensure_bridge", side_effect=fake_ensure) as ensure:
        await _setup(hass, entry, coordinator, client, order)

    assert order == ["bridge:True", "platforms"]
    assert ensure.await_args.args[0] is coordinator


@pytest.mark.asyncio
async def test_option_switches_the_bridge_off(hass):
    entry, coordinator, client = _entry({CONF_BRIDGE_ENABLED: False})
    with patch("custom_components.sinum.ensure_bridge", new_callable=AsyncMock) as ensure:
        await _setup(hass, entry, coordinator, client, [])
    assert ensure.await_args.args[1] is False


@pytest.mark.asyncio
async def test_a_switched_off_bridge_leaves_nothing_in_the_registries(hass):
    entry, coordinator, client = _entry({CONF_BRIDGE_ENABLED: False})
    with (
        patch("custom_components.sinum.ensure_bridge", new_callable=AsyncMock),
        patch("custom_components.sinum.remove_bridge_registry_entries") as cleanup,
    ):
        await _setup(hass, entry, coordinator, client, [])
    cleanup.assert_called_once_with(hass, "hub_a")


@pytest.mark.asyncio
async def test_a_switched_on_bridge_keeps_its_registry_entries(hass):
    entry, coordinator, client = _entry()
    with (
        patch("custom_components.sinum.ensure_bridge", new_callable=AsyncMock),
        patch("custom_components.sinum.remove_bridge_registry_entries") as cleanup,
    ):
        await _setup(hass, entry, coordinator, client, [])
    cleanup.assert_not_called()


def test_options_form_offers_the_bridge_switch_on_by_default():
    schema = _options_schema(lambda _key, default: default)
    assert schema({})[CONF_BRIDGE_ENABLED] is True
    assert schema({CONF_BRIDGE_ENABLED: False})[CONF_BRIDGE_ENABLED] is False
