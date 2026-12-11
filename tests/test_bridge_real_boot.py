"""The real setup with the real bridge install, through Home Assistant's own setup, platforms and services.

conftest's autouse ``_no_bridge_install`` replaces ``ensure_bridge`` for every other test, and the bridge's own
tests run it without a real Home Assistant. This file overrides that fixture, so a fresh hub must get the bridge
and its entities, a restart must adopt the installed bridge without writing to the hub, and an older bridge must
be updated once with its elements kept.
"""

from __future__ import annotations

import json
from typing import Any
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from homeassistant.helpers import entity_registry as er
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.sinum._bridge_model import build_bridge_device
from custom_components.sinum.const import (
    AUTH_MODE_TOKEN,
    BRIDGE_VERSION,
    CONF_API_TOKEN,
    CONF_AUTH_MODE,
    CONF_MQTT_ENABLED,
    CONF_WS_ENABLED,
    DOMAIN,
)

pytestmark = pytest.mark.filterwarnings(
    "ignore:coroutine 'AsyncMockMixin._execute_mock_call' was never awaited:RuntimeWarning"
)

BRIDGE_ID = 93
STATUS = "sensor.home_assistant_bridge_status"
HUB_EVENT = "event.home_assistant_bridge_hub_event"


@pytest.fixture(autouse=True)
def _no_bridge_install():
    """Override conftest's stub: this file runs the real ensure_bridge."""
    yield


def _bridge_on_hub(version: str = BRIDGE_VERSION, status: str = "") -> dict[str, Any]:
    device = {**build_bridge_device(), "id": BRIDGE_ID}
    device["integration_version"] = device["version"] = version
    for element in device["elements"]:
        if element["name"] == "status":
            element["value"] = status
    return device


def _hub_with(mock_client: MagicMock, *extra: dict[str, Any]) -> MagicMock:
    listed = mock_client.get_virtual_devices.return_value
    mock_client.get_virtual_devices = AsyncMock(return_value=[*listed, *extra])
    mock_client.create_virtual_device = AsyncMock(return_value=_bridge_on_hub())
    mock_client.patch_virtual_device = AsyncMock(return_value={})
    mock_client.delete_virtual_device = AsyncMock(return_value=None)
    mock_client.command_device = AsyncMock(return_value={})
    return mock_client


async def _boot(hass, client: MagicMock) -> MockConfigEntry:
    entry = MockConfigEntry(
        domain=DOMAIN,
        entry_id="bridge_boot_entry",
        title="Sinum",
        data={
            "host": "10.0.0.1",
            CONF_AUTH_MODE: AUTH_MODE_TOKEN,
            CONF_API_TOKEN: "test-token",
            CONF_WS_ENABLED: False,
            CONF_MQTT_ENABLED: False,
        },
    )
    entry.add_to_hass(hass)
    with patch("custom_components.sinum.SinumClient", return_value=client):
        assert await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()
    return entry


def _sent(client: MagicMock) -> tuple[tuple, dict]:
    args = client.command_device.await_args.args
    return args[:3], json.loads(args[3][args[2]])


async def test_a_fresh_hub_gets_the_bridge_and_its_entities(
    hass, enable_custom_integrations, mock_client
):
    client = _hub_with(mock_client)

    entry = await _boot(hass, client)

    client.create_virtual_device.assert_awaited_once()
    assert entry.runtime_data.bridge_device_id == BRIDGE_ID
    registry = er.async_get(hass)
    assert registry.async_get(STATUS) is not None
    assert registry.async_get(HUB_EVENT) is not None


async def test_notifications_go_to_the_bridge_notify_command(
    hass, enable_custom_integrations, mock_client
):
    client = _hub_with(mock_client)
    entry = await _boot(hass, client)
    notify_entity = er.async_get(hass).async_get_entity_id(
        "notify", DOMAIN, f"{entry.entry_id}_notify"
    )

    await hass.services.async_call(
        "notify",
        "send_message",
        {"entity_id": notify_entity, "title": "Door", "message": "Front door open"},
        blocking=True,
    )
    target, body = _sent(client)
    assert target == ("virtual", BRIDGE_ID, "notify")
    assert body == {"title": "Door", "message": "Front door open", "level": "info"}

    await hass.services.async_call(
        DOMAIN,
        "send_notification",
        {"title": "Fire", "message": "Smoke", "level": "error"},
        blocking=True,
    )
    target, body = _sent(client)
    assert target == ("virtual", BRIDGE_ID, "notify")
    assert body == {"title": "Fire", "message": "Smoke", "level": "error"}


async def test_a_restart_adopts_the_installed_bridge_without_writing(
    hass, enable_custom_integrations, mock_client
):
    client = _hub_with(mock_client, _bridge_on_hub(status="#4 notify ok: info"))

    entry = await _boot(hass, client)

    client.create_virtual_device.assert_not_awaited()
    client.patch_virtual_device.assert_not_awaited()
    client.delete_virtual_device.assert_not_awaited()
    assert entry.runtime_data.bridge_device_id == BRIDGE_ID
    assert hass.states.get(STATUS).state == "#4 notify ok: info"


async def test_an_older_bridge_is_updated_once_and_keeps_its_elements(
    hass, enable_custom_integrations, mock_client
):
    installed = _bridge_on_hub(version="0.9.0", status="#4 notify ok: info")
    client = _hub_with(mock_client, installed)

    await _boot(hass, client)

    client.create_virtual_device.assert_not_awaited()
    client.patch_virtual_device.assert_awaited_once()
    device_id, payload = client.patch_virtual_device.await_args.args
    assert device_id == BRIDGE_ID
    assert payload["integration_version"] == BRIDGE_VERSION
    assert payload["elements"] == installed["elements"]
    assert "lua_extensions" not in payload
