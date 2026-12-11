"""Tests for the hub restart button and the shared restart helper."""

from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock

import pytest
from homeassistant.components.button import ButtonDeviceClass
from homeassistant.const import EntityCategory
from homeassistant.exceptions import HomeAssistantError

from custom_components.sinum._hub_commands import reboot_hub
from custom_components.sinum.api import (
    SinumAuthError,
    SinumConnectionError,
    SinumNotSupportedError,
)
from custom_components.sinum.button import async_setup_entry
from custom_components.sinum.button_hub import SinumHubRebootButton


def _coordinator() -> MagicMock:
    c = MagicMock()
    c.hub_info = {"name": "TestHub", "device_type": "sinum_pro", "version": "1.26.0"}
    c.scenes = []
    c.client.reboot_hub = AsyncMock(return_value=None)
    return c


class TestSinumHubRebootButton:
    def test_is_disabled_by_default(self):
        button = SinumHubRebootButton(_coordinator(), "entry")
        assert button.entity_registry_enabled_default is False

    def test_restart_device_class_and_config_category(self):
        button = SinumHubRebootButton(_coordinator(), "entry")
        assert button.device_class == ButtonDeviceClass.RESTART
        assert button.entity_category == EntityCategory.CONFIG

    def test_unique_id_and_translation_key(self):
        button = SinumHubRebootButton(_coordinator(), "entry")
        assert button.unique_id == "entry_hub_reboot"
        assert button.translation_key == "hub_reboot"

    def test_sits_on_the_hub_device(self):
        button = SinumHubRebootButton(_coordinator(), "entry")
        assert button.device_info["identifiers"] == {("sinum", "entry_hub")}

    @pytest.mark.asyncio
    async def test_press_restarts_the_hub(self):
        coordinator = _coordinator()
        await SinumHubRebootButton(coordinator, "entry").async_press()
        coordinator.client.reboot_hub.assert_awaited_once_with()


class TestRebootHelper:
    @pytest.mark.asyncio
    async def test_calls_the_client(self):
        client = MagicMock()
        client.reboot_hub = AsyncMock(return_value=None)
        await reboot_hub(client)
        client.reboot_hub.assert_awaited_once_with()

    @pytest.mark.asyncio
    async def test_missing_endpoint_becomes_a_readable_error(self):
        client = MagicMock()
        client.reboot_hub = AsyncMock(side_effect=SinumNotSupportedError("404"))
        with pytest.raises(HomeAssistantError, match="does not support"):
            await reboot_hub(client)

    @pytest.mark.asyncio
    async def test_connection_error_becomes_a_readable_error(self):
        client = MagicMock()
        client.reboot_hub = AsyncMock(side_effect=SinumConnectionError("boom"))
        with pytest.raises(HomeAssistantError, match="Could not restart"):
            await reboot_hub(client)

    @pytest.mark.asyncio
    async def test_rejected_token_becomes_a_readable_error(self):
        client = MagicMock()
        client.reboot_hub = AsyncMock(side_effect=SinumAuthError("rejected"))
        with pytest.raises(HomeAssistantError, match="Could not restart"):
            await reboot_hub(client)


class TestButtonSetup:
    @pytest.mark.asyncio
    async def test_setup_adds_the_restart_button_next_to_scenes(self):
        coordinator = _coordinator()
        coordinator.scenes = [{"id": 1, "name": "A"}]
        entry = MagicMock()
        entry.runtime_data = coordinator
        entry.entry_id = "entry"
        added: list = []
        await async_setup_entry(MagicMock(), entry, lambda e, **_: added.extend(e))
        assert [type(e).__name__ for e in added] == ["SinumSceneButton", "SinumHubRebootButton"]
