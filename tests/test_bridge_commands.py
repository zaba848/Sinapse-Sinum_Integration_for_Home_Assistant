"""Commands that go through the Home Assistant bridge: notifications and hub function calls."""

from __future__ import annotations

import json
from unittest.mock import AsyncMock, MagicMock

import pytest
from homeassistant.exceptions import HomeAssistantError

from custom_components.sinum._bridge_commands import call_hub_function, send_hub_notification
from custom_components.sinum.api import (
    SinumAuthError,
    SinumConnectionError,
    SinumNotSupportedError,
)


def _coordinator(bridge_id: int | None = 93) -> MagicMock:
    c = MagicMock()
    c.bridge_device_id = bridge_id
    c.client.command_device = AsyncMock(return_value={})
    c.client.send_notification = AsyncMock(return_value=None)
    return c


def _sent(coordinator: MagicMock) -> tuple[tuple, dict]:
    call = coordinator.client.command_device.await_args
    command = call.args[2]
    return call.args, json.loads(call.args[3][command])


class TestNotificationThroughTheBridge:
    @pytest.mark.asyncio
    async def test_goes_to_the_bridge_notify_command_with_a_json_string(self):
        coordinator = _coordinator()
        await send_hub_notification(coordinator, "Door", "Front door open")
        args, body = _sent(coordinator)
        assert args[:3] == ("virtual", 93, "notify")
        assert body == {"title": "Door", "message": "Front door open", "level": "info"}
        coordinator.client.send_notification.assert_not_awaited()

    @pytest.mark.asyncio
    async def test_level_and_users_are_passed_on(self):
        coordinator = _coordinator()
        await send_hub_notification(coordinator, "Fire", "Smoke", level="error", users=[1, 3])
        _, body = _sent(coordinator)
        assert (body["level"], body["users"]) == ("error", [1, 3])

    @pytest.mark.asyncio
    async def test_keeps_non_ascii_text_readable(self):
        coordinator = _coordinator()
        await send_hub_notification(coordinator, "Zażółć", "gęślą jaźń")
        raw = coordinator.client.command_device.await_args.args[3]["notify"]
        assert "Zażółć" in raw

    @pytest.mark.asyncio
    async def test_hub_errors_become_readable_errors(self):
        for error in (SinumConnectionError("503"), SinumNotSupportedError("404")):
            coordinator = _coordinator()
            coordinator.client.command_device = AsyncMock(side_effect=error)
            with pytest.raises(HomeAssistantError, match="Could not send"):
                await send_hub_notification(coordinator, "t", "m")


class TestNotificationWithoutTheBridge:
    @pytest.mark.asyncio
    async def test_uses_the_rest_endpoint_as_before(self):
        coordinator = _coordinator(bridge_id=None)
        await send_hub_notification(coordinator, "Door", "open")
        coordinator.client.send_notification.assert_awaited_once_with(title="Door", message="open")
        coordinator.client.command_device.assert_not_awaited()

    @pytest.mark.asyncio
    async def test_hub_without_the_endpoint_points_at_the_bridge(self):
        # firmware 1.26 has no REST push endpoint but can push through the bridge, so "this hub
        # does not support push notifications" would be wrong there
        coordinator = _coordinator(bridge_id=None)
        coordinator.client.send_notification = AsyncMock(side_effect=SinumNotSupportedError("404"))
        with pytest.raises(HomeAssistantError, match="sinum.install_bridge") as caught:
            await send_hub_notification(coordinator, "t", "m")
        assert "does not support push" not in str(caught.value)


class TestCallHubFunction:
    @pytest.mark.asyncio
    async def test_sends_function_and_argument_to_the_call_command(self):
        coordinator = _coordinator()
        await call_hub_function(coordinator, "ping", {"n": 1})
        args, body = _sent(coordinator)
        assert args[:3] == ("virtual", 93, "call")
        assert body == {"function": "ping", "argument": {"n": 1}}

    @pytest.mark.asyncio
    async def test_argument_is_optional(self):
        coordinator = _coordinator()
        await call_hub_function(coordinator, "ping", None)
        assert _sent(coordinator)[1] == {"function": "ping"}

    @pytest.mark.asyncio
    async def test_needs_the_bridge(self):
        coordinator = _coordinator(bridge_id=None)
        with pytest.raises(HomeAssistantError, match="bridge is not installed"):
            await call_hub_function(coordinator, "ping", None)

    @pytest.mark.asyncio
    async def test_hub_errors_become_readable_errors(self):
        coordinator = _coordinator()
        coordinator.client.command_device = AsyncMock(side_effect=SinumConnectionError("boom"))
        with pytest.raises(HomeAssistantError, match="Could not call"):
            await call_hub_function(coordinator, "ping", None)


class TestUsersWithoutABridge:
    @pytest.mark.asyncio
    async def test_a_message_for_chosen_users_is_not_broadcast_to_everyone(self):
        coordinator = _coordinator(bridge_id=None)
        with pytest.raises(HomeAssistantError, match="needs the Home Assistant bridge"):
            await send_hub_notification(coordinator, "t", "m", users=[1])
        coordinator.client.send_notification.assert_not_awaited()

    @pytest.mark.asyncio
    async def test_without_users_the_rest_fallback_still_works(self):
        coordinator = _coordinator(bridge_id=None)
        await send_hub_notification(coordinator, "t", "m")
        coordinator.client.send_notification.assert_awaited_once()


class TestRejectedToken:
    """A rejected token must reach the caller as a HomeAssistantError.

    Any other exception shows "Unknown error" and stops an automation even with continue_on_error.
    """

    @pytest.mark.asyncio
    async def test_notification_through_the_bridge(self):
        coordinator = _coordinator()
        coordinator.client.command_device = AsyncMock(side_effect=SinumAuthError("rejected"))
        with pytest.raises(HomeAssistantError, match="Could not send"):
            await send_hub_notification(coordinator, "t", "m")

    @pytest.mark.asyncio
    async def test_hub_function_call(self):
        coordinator = _coordinator()
        coordinator.client.command_device = AsyncMock(side_effect=SinumAuthError("rejected"))
        with pytest.raises(HomeAssistantError, match="Could not call"):
            await call_hub_function(coordinator, "garage", None)

    @pytest.mark.asyncio
    @pytest.mark.parametrize("error", [SinumAuthError("rejected"), SinumConnectionError("503")])
    async def test_notification_over_rest(self, error):
        coordinator = _coordinator(bridge_id=None)
        coordinator.client.send_notification = AsyncMock(side_effect=error)
        with pytest.raises(HomeAssistantError, match="Could not send"):
            await send_hub_notification(coordinator, "t", "m")


class TestEmptyTitle:
    """The bridge drops a push without a title, so an empty one gets the notify entity's default."""

    @pytest.mark.asyncio
    async def test_through_the_bridge(self):
        coordinator = _coordinator()
        await send_hub_notification(coordinator, "", "Front door open")
        _, body = _sent(coordinator)
        assert body["title"] == "Sinum"

    @pytest.mark.asyncio
    async def test_over_rest(self):
        coordinator = _coordinator(bridge_id=None)
        await send_hub_notification(coordinator, "", "Front door open")
        coordinator.client.send_notification.assert_awaited_once_with(
            title="Sinum", message="Front door open"
        )
