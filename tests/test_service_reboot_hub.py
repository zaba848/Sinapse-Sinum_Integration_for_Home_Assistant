"""Tests for the sinum.reboot_hub service."""

from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from homeassistant.core import Context
from homeassistant.exceptions import HomeAssistantError, Unauthorized

from custom_components.sinum import async_setup_entry, async_unload_entry
from custom_components.sinum.api import SinumConnectionError
from custom_components.sinum.const import ATTR_ENTRY_ID, DOMAIN, SERVICE_REBOOT_HUB


def _entry(entry_id: str):
    client = MagicMock()
    client.login = AsyncMock()
    client.reboot_hub = AsyncMock(return_value=None)
    coordinator = MagicMock()
    coordinator.async_config_entry_first_refresh = AsyncMock()
    coordinator.client = client
    coordinator.hub_info = {"name": entry_id}
    coordinator.mqtt_bridge = None
    coordinator.data = {}
    entry = MagicMock()
    entry.entry_id = entry_id
    entry.title = entry_id
    entry.options = {}
    entry.data = {"host": "10.0.0.1", "auth_mode": "token", "api_token": "tok"}
    return entry, coordinator, client


async def _setup(hass, *triples):
    clients = [t[2] for t in triples]
    coordinators = [t[1] for t in triples]
    with (
        patch("custom_components.sinum.SinumCoordinator", side_effect=coordinators),
        patch("custom_components.sinum.SinumClient", side_effect=clients),
        patch("custom_components.sinum.async_get_clientsession", return_value=MagicMock()),
        patch.object(hass.config_entries, "async_forward_entry_setups", new_callable=AsyncMock),
    ):
        for entry, _, _ in triples:
            await async_setup_entry(hass, entry)


class TestRebootHubService:
    @pytest.mark.asyncio
    async def test_service_is_registered_and_restarts_the_hub(self, hass):
        entry, _, client = _entry("hub_a")
        await _setup(hass, (entry, _, client))
        assert hass.services.has_service(DOMAIN, SERVICE_REBOOT_HUB)

        await hass.services.async_call(DOMAIN, SERVICE_REBOOT_HUB, {}, blocking=True)

        client.reboot_hub.assert_awaited_once_with()

    @pytest.mark.asyncio
    async def test_entry_id_picks_the_hub(self, hass):
        a, ca, cla = _entry("hub_a")
        b, cb, clb = _entry("hub_b")
        await _setup(hass, (a, ca, cla), (b, cb, clb))

        await hass.services.async_call(
            DOMAIN, SERVICE_REBOOT_HUB, {ATTR_ENTRY_ID: "hub_b"}, blocking=True
        )

        clb.reboot_hub.assert_awaited_once_with()
        cla.reboot_hub.assert_not_awaited()

    @pytest.mark.asyncio
    async def test_two_hubs_without_entry_id_is_an_error(self, hass):
        a, ca, cla = _entry("hub_a")
        b, cb, clb = _entry("hub_b")
        await _setup(hass, (a, ca, cla), (b, cb, clb))

        with pytest.raises(HomeAssistantError, match="entry_id is required"):
            await hass.services.async_call(DOMAIN, SERVICE_REBOOT_HUB, {}, blocking=True)

        cla.reboot_hub.assert_not_awaited()
        clb.reboot_hub.assert_not_awaited()

    @pytest.mark.asyncio
    async def test_hub_failure_reaches_the_caller(self, hass):
        entry, coordinator, client = _entry("hub_a")
        client.reboot_hub = AsyncMock(side_effect=SinumConnectionError("down"))
        await _setup(hass, (entry, coordinator, client))

        with pytest.raises(HomeAssistantError, match="Could not restart"):
            await hass.services.async_call(DOMAIN, SERVICE_REBOOT_HUB, {}, blocking=True)

    @pytest.mark.asyncio
    async def test_service_goes_away_with_the_last_hub(self, hass):
        entry, coordinator, client = _entry("hub_a")
        await _setup(hass, (entry, coordinator, client))
        with patch.object(
            hass.config_entries, "async_unload_platforms", new_callable=AsyncMock
        ) as unload:
            unload.return_value = True
            await async_unload_entry(hass, entry)
        assert not hass.services.has_service(DOMAIN, SERVICE_REBOOT_HUB)

    @pytest.mark.asyncio
    async def test_non_admin_user_cannot_restart_the_hub(self, hass, hass_read_only_user):
        entry, coordinator, client = _entry("hub_a")
        await _setup(hass, (entry, coordinator, client))

        with pytest.raises(Unauthorized):
            await hass.services.async_call(
                DOMAIN,
                SERVICE_REBOOT_HUB,
                {},
                blocking=True,
                context=Context(user_id=hass_read_only_user.id),
            )

        client.reboot_hub.assert_not_awaited()

    @pytest.mark.asyncio
    async def test_admin_user_can_restart_the_hub(self, hass, hass_admin_user):
        entry, coordinator, client = _entry("hub_a")
        await _setup(hass, (entry, coordinator, client))

        await hass.services.async_call(
            DOMAIN,
            SERVICE_REBOOT_HUB,
            {},
            blocking=True,
            context=Context(user_id=hass_admin_user.id),
        )

        client.reboot_hub.assert_awaited_once_with()
