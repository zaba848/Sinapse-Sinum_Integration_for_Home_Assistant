"""Services that use the Home Assistant bridge on the hub."""

from __future__ import annotations

import json
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
import voluptuous as vol
from homeassistant.core import Context
from homeassistant.exceptions import HomeAssistantError, Unauthorized

from custom_components.sinum import async_setup_entry, async_unload_entry
from custom_components.sinum.const import (
    ATTR_ENTRY_ID,
    CONF_BRIDGE_ENABLED,
    DOMAIN,
    SERVICE_CALL_HUB_FUNCTION,
    SERVICE_INSTALL_BRIDGE,
    SERVICE_REMOVE_BRIDGE,
    SERVICE_SEND_NOTIFICATION,
)


def _entry(entry_id: str = "hub_a", bridge_id: int | None = 93):
    client = MagicMock()
    client.login = AsyncMock()
    client.command_device = AsyncMock(return_value={})
    client.send_notification = AsyncMock(return_value=None)
    coordinator = MagicMock()
    coordinator.async_config_entry_first_refresh = AsyncMock()
    coordinator.client = client
    coordinator.hub_info = {"name": entry_id}
    coordinator.mqtt_bridge = None
    coordinator.data = {}
    coordinator.bridge_device_id = bridge_id
    entry = MagicMock()
    entry.entry_id = entry_id
    entry.title = entry_id
    entry.options = {}
    entry.data = {"host": "10.0.0.1", "auth_mode": "token", "api_token": "tok"}
    coordinator.config_entry = entry
    return entry, coordinator, client


async def _setup(hass, *triples):
    with (
        patch("custom_components.sinum.SinumCoordinator", side_effect=[t[1] for t in triples]),
        patch("custom_components.sinum.SinumClient", side_effect=[t[2] for t in triples]),
        patch("custom_components.sinum.async_get_clientsession", return_value=MagicMock()),
        patch.object(hass.config_entries, "async_forward_entry_setups", new_callable=AsyncMock),
    ):
        for entry, _, _ in triples:
            await async_setup_entry(hass, entry)


def _payload(client: MagicMock) -> tuple[str, dict]:
    args = client.command_device.await_args.args
    return args[2], json.loads(args[3][args[2]])


class TestSendNotification:
    @pytest.mark.asyncio
    async def test_goes_through_the_bridge_when_it_is_installed(self, hass):
        entry, coordinator, client = _entry()
        await _setup(hass, (entry, coordinator, client))
        await hass.services.async_call(
            DOMAIN, SERVICE_SEND_NOTIFICATION, {"title": "T", "message": "M"}, blocking=True
        )
        command, body = _payload(client)
        assert command == "notify"
        assert body == {"title": "T", "message": "M", "level": "info"}
        client.send_notification.assert_not_awaited()

    @pytest.mark.asyncio
    async def test_level_and_users(self, hass):
        entry, coordinator, client = _entry()
        await _setup(hass, (entry, coordinator, client))
        await hass.services.async_call(
            DOMAIN,
            SERVICE_SEND_NOTIFICATION,
            {"title": "T", "message": "M", "level": "error", "users": [1, 2]},
            blocking=True,
        )
        assert _payload(client)[1]["level"] == "error"
        assert _payload(client)[1]["users"] == [1, 2]

    @pytest.mark.asyncio
    async def test_a_single_user_id_is_accepted(self, hass):
        entry, coordinator, client = _entry()
        await _setup(hass, (entry, coordinator, client))
        await hass.services.async_call(
            DOMAIN,
            SERVICE_SEND_NOTIFICATION,
            {"title": "T", "message": "M", "users": 3},
            blocking=True,
        )
        assert _payload(client)[1]["users"] == [3]

    @pytest.mark.asyncio
    async def test_unknown_level_is_refused(self, hass):
        entry, coordinator, client = _entry()
        await _setup(hass, (entry, coordinator, client))
        with pytest.raises(vol.Invalid):
            await hass.services.async_call(
                DOMAIN,
                SERVICE_SEND_NOTIFICATION,
                {"title": "T", "message": "M", "level": "critical"},
                blocking=True,
            )

    @pytest.mark.asyncio
    async def test_without_the_bridge_it_stays_on_the_rest_endpoint(self, hass):
        entry, coordinator, client = _entry(bridge_id=None)
        await _setup(hass, (entry, coordinator, client))
        await hass.services.async_call(
            DOMAIN, SERVICE_SEND_NOTIFICATION, {"title": "T", "message": "M"}, blocking=True
        )
        client.send_notification.assert_awaited_once_with(title="T", message="M")
        client.command_device.assert_not_awaited()

    @pytest.mark.asyncio
    async def test_without_entry_id_every_hub_gets_it(self, hass):
        a, ca, cla = _entry("hub_a")
        b, cb, clb = _entry("hub_b", bridge_id=94)
        await _setup(hass, (a, ca, cla), (b, cb, clb))
        await hass.services.async_call(
            DOMAIN, SERVICE_SEND_NOTIFICATION, {"title": "T", "message": "M"}, blocking=True
        )
        cla.command_device.assert_awaited_once()
        clb.command_device.assert_awaited_once()

    @pytest.mark.asyncio
    async def test_entry_id_sends_through_that_hub_only(self, hass):
        # user ids belong to one hub, so a message for chosen users must be able to name it
        a, ca, cla = _entry("hub_a")
        b, cb, clb = _entry("hub_b", bridge_id=94)
        await _setup(hass, (a, ca, cla), (b, cb, clb))
        await hass.services.async_call(
            DOMAIN,
            SERVICE_SEND_NOTIFICATION,
            {"title": "T", "message": "M", "users": [1], ATTR_ENTRY_ID: "hub_b"},
            blocking=True,
        )
        cla.command_device.assert_not_awaited()
        assert _payload(clb)[1]["users"] == [1]

    @pytest.mark.asyncio
    async def test_an_entry_id_that_is_not_loaded_is_an_error(self, hass):
        entry, coordinator, client = _entry()
        await _setup(hass, (entry, coordinator, client))
        with pytest.raises(HomeAssistantError, match="not loaded"):
            await hass.services.async_call(
                DOMAIN,
                SERVICE_SEND_NOTIFICATION,
                {"title": "T", "message": "M", ATTR_ENTRY_ID: "nope"},
                blocking=True,
            )
        client.command_device.assert_not_awaited()


class TestCallHubFunction:
    @pytest.mark.asyncio
    async def test_runs_the_function_through_the_bridge(self, hass, hass_admin_user):
        entry, coordinator, client = _entry()
        await _setup(hass, (entry, coordinator, client))
        await hass.services.async_call(
            DOMAIN,
            SERVICE_CALL_HUB_FUNCTION,
            {"function": "ping", "argument": {"n": 1}},
            blocking=True,
            context=Context(user_id=hass_admin_user.id),
        )
        assert _payload(client) == ("call", {"function": "ping", "argument": {"n": 1}})

    @pytest.mark.asyncio
    async def test_only_administrators(self, hass, hass_read_only_user):
        entry, coordinator, client = _entry()
        await _setup(hass, (entry, coordinator, client))
        with pytest.raises(Unauthorized):
            await hass.services.async_call(
                DOMAIN,
                SERVICE_CALL_HUB_FUNCTION,
                {"function": "ping"},
                blocking=True,
                context=Context(user_id=hass_read_only_user.id),
            )
        client.command_device.assert_not_awaited()

    @pytest.mark.asyncio
    async def test_picks_the_hub_by_entry_id(self, hass):
        a, ca, cla = _entry("hub_a")
        b, cb, clb = _entry("hub_b")
        await _setup(hass, (a, ca, cla), (b, cb, clb))
        await hass.services.async_call(
            DOMAIN,
            SERVICE_CALL_HUB_FUNCTION,
            {"function": "ping", ATTR_ENTRY_ID: "hub_b"},
            blocking=True,
        )
        clb.command_device.assert_awaited_once()
        cla.command_device.assert_not_awaited()

    @pytest.mark.asyncio
    async def test_a_hub_without_the_bridge_is_an_error(self, hass):
        entry, coordinator, client = _entry(bridge_id=None)
        await _setup(hass, (entry, coordinator, client))
        with pytest.raises(HomeAssistantError, match="bridge is not installed"):
            await hass.services.async_call(
                DOMAIN, SERVICE_CALL_HUB_FUNCTION, {"function": "ping"}, blocking=True
            )


class TestInstallAndRemove:
    @pytest.mark.asyncio
    async def test_install_switches_the_option_on_and_lets_the_listener_reload(self, hass):
        entry, coordinator, client = _entry(bridge_id=None)
        await _setup(hass, (entry, coordinator, client))
        with (
            patch(
                "custom_components.sinum.services_bridge.ensure_bridge",
                new_callable=AsyncMock,
                return_value=93,
            ) as ensure,
            patch.object(hass.config_entries, "async_update_entry", return_value=True) as update,
            patch.object(hass.config_entries, "async_schedule_reload") as reload,
        ):
            await hass.services.async_call(DOMAIN, SERVICE_INSTALL_BRIDGE, {}, blocking=True)
        assert ensure.await_args.args[1] is True
        assert update.call_args.kwargs["options"][CONF_BRIDGE_ENABLED] is True
        reload.assert_not_called()

    @pytest.mark.asyncio
    async def test_install_reloads_when_the_option_was_already_on(self, hass):
        entry, coordinator, client = _entry(bridge_id=None)
        await _setup(hass, (entry, coordinator, client))
        with (
            patch(
                "custom_components.sinum.services_bridge.ensure_bridge", AsyncMock(return_value=93)
            ),
            patch.object(hass.config_entries, "async_update_entry", return_value=False),
            patch.object(hass.config_entries, "async_schedule_reload") as reload,
        ):
            await hass.services.async_call(DOMAIN, SERVICE_INSTALL_BRIDGE, {}, blocking=True)
        reload.assert_called_once_with("hub_a")

    @pytest.mark.asyncio
    async def test_install_that_the_hub_refuses_is_an_error(self, hass):
        entry, coordinator, client = _entry(bridge_id=None)
        await _setup(hass, (entry, coordinator, client))
        with (
            patch(
                "custom_components.sinum.services_bridge.ensure_bridge",
                AsyncMock(return_value=None),
            ),
            patch.object(hass.config_entries, "async_update_entry") as update,
            pytest.raises(HomeAssistantError, match="Could not install"),
        ):
            await hass.services.async_call(DOMAIN, SERVICE_INSTALL_BRIDGE, {}, blocking=True)
        update.assert_not_called()

    @pytest.mark.asyncio
    async def test_remove_deletes_the_bridge_and_switches_the_option_off(self, hass):
        entry, coordinator, client = _entry()
        await _setup(hass, (entry, coordinator, client))
        with (
            patch(
                "custom_components.sinum.services_bridge.remove_bridge",
                new_callable=AsyncMock,
                return_value=True,
            ) as remove,
            patch.object(hass.config_entries, "async_update_entry", return_value=True) as update,
            patch.object(hass.config_entries, "async_schedule_reload") as reload,
        ):
            await hass.services.async_call(DOMAIN, SERVICE_REMOVE_BRIDGE, {}, blocking=True)
        remove.assert_awaited_once_with(coordinator)
        assert update.call_args.kwargs["options"][CONF_BRIDGE_ENABLED] is False
        reload.assert_not_called()

    @pytest.mark.asyncio
    async def test_install_and_remove_are_admin_only(self, hass, hass_read_only_user):
        entry, coordinator, client = _entry()
        await _setup(hass, (entry, coordinator, client))
        for service in (SERVICE_INSTALL_BRIDGE, SERVICE_REMOVE_BRIDGE):
            with pytest.raises(Unauthorized):
                await hass.services.async_call(
                    DOMAIN,
                    service,
                    {},
                    blocking=True,
                    context=Context(user_id=hass_read_only_user.id),
                )


@pytest.mark.asyncio
async def test_bridge_services_go_away_with_the_last_hub(hass):
    entry, coordinator, client = _entry()
    await _setup(hass, (entry, coordinator, client))
    assert hass.services.has_service(DOMAIN, SERVICE_CALL_HUB_FUNCTION)
    with patch.object(
        hass.config_entries, "async_unload_platforms", new_callable=AsyncMock
    ) as unload:
        unload.return_value = True
        await async_unload_entry(hass, entry)
    for service in (SERVICE_CALL_HUB_FUNCTION, SERVICE_INSTALL_BRIDGE, SERVICE_REMOVE_BRIDGE):
        assert not hass.services.has_service(DOMAIN, service)
