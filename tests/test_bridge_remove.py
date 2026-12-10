"""remove_bridge deletes the device from the hub and forgets it."""

from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock

import pytest
from homeassistant.exceptions import HomeAssistantError

from custom_components.sinum._bridge_model import set_element_value
from custom_components.sinum.api import SinumConnectionError
from custom_components.sinum.bridge import remove_bridge
from custom_components.sinum.const import BRIDGE_UID


def _coordinator(bridge_id=93):
    c = MagicMock()
    c.bridge_device_id = bridge_id
    c.virtual_devices = {93: {"id": 93}, 5: {"id": 5}}
    c.client.delete_virtual_device = AsyncMock(return_value=None)
    return c


@pytest.mark.asyncio
async def test_deletes_the_device_and_clears_the_store():
    coordinator = _coordinator()
    assert await remove_bridge(coordinator) is True
    coordinator.client.delete_virtual_device.assert_awaited_once_with(93)
    assert coordinator.virtual_devices == {5: {"id": 5}}
    assert coordinator.bridge_device_id is None


@pytest.mark.asyncio
async def test_a_bridge_left_on_the_hub_by_the_off_option_is_found_by_its_uid():
    coordinator = _coordinator(bridge_id=None)
    coordinator.virtual_devices = {93: {"id": 93, "integration_uid": BRIDGE_UID}, 5: {"id": 5}}
    assert await remove_bridge(coordinator) is True
    coordinator.client.delete_virtual_device.assert_awaited_once_with(93)
    assert 93 not in coordinator.virtual_devices


@pytest.mark.asyncio
async def test_nothing_to_remove_is_not_an_error():
    coordinator = _coordinator(bridge_id=None)
    assert await remove_bridge(coordinator) is False
    coordinator.client.delete_virtual_device.assert_not_awaited()


@pytest.mark.asyncio
async def test_hub_failure_keeps_the_bridge_and_raises():
    coordinator = _coordinator()
    coordinator.client.delete_virtual_device = AsyncMock(side_effect=SinumConnectionError("503"))
    with pytest.raises(HomeAssistantError, match="Could not remove"):
        await remove_bridge(coordinator)
    assert coordinator.bridge_device_id == 93
    assert 93 in coordinator.virtual_devices


class TestSetElementValue:
    def test_updates_the_named_element(self):
        device = {"elements": [{"name": "status", "value": "a"}, {"name": "event", "value": ""}]}
        assert set_element_value(device, "status", "b") is True
        assert device["elements"][0]["value"] == "b"
        assert device["elements"][1]["value"] == ""

    def test_unknown_element_or_missing_list_changes_nothing(self):
        device = {"elements": [{"name": "status", "value": "a"}]}
        assert set_element_value(device, "nope", "x") is False
        assert set_element_value({}, "status", "x") is False
        assert device["elements"][0]["value"] == "a"
