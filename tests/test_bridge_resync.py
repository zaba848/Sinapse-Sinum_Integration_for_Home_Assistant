"""The bridge id follows the bridge on the hub: deleted in the app, or recreated under another id."""

from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from custom_components.sinum.bridge import ensure_bridge
from custom_components.sinum.const import BRIDGE_UID
from custom_components.sinum.coordinator import SinumCoordinator


def _bridge(device_id):
    return {"id": device_id, "class": "virtual", "integration_uid": BRIDGE_UID}


@pytest.fixture
def coordinator(mock_client):
    hass = MagicMock()
    hass.loop = MagicMock()
    hass.config_entries = MagicMock()
    with patch("homeassistant.helpers.frame.report_usage", return_value=None):
        return SinumCoordinator(hass, mock_client, scan_interval=30)


async def _poll(coordinator, mock_client, virtual):
    mock_client.get_virtual_devices = AsyncMock(return_value=virtual)
    with patch.object(coordinator, "async_set_updated_data"):
        await coordinator._async_update_data()


class TestBridgeIdFollowsTheHub:
    @pytest.mark.asyncio
    async def test_a_deleted_bridge_stops_being_used(self, coordinator, mock_client):
        coordinator.bridge_enabled = True
        coordinator.bridge_device_id = 93
        await _poll(coordinator, mock_client, [{"id": 10, "type": "thermostat"}])
        assert coordinator.bridge_device_id is None

    @pytest.mark.asyncio
    async def test_a_recreated_bridge_is_found_under_its_new_id(self, coordinator, mock_client):
        coordinator.bridge_enabled = True
        coordinator.bridge_device_id = 93
        await _poll(coordinator, mock_client, [_bridge(120)])
        assert coordinator.bridge_device_id == 120

    @pytest.mark.asyncio
    async def test_a_bridge_that_is_still_there_keeps_its_id(self, coordinator, mock_client):
        coordinator.bridge_enabled = True
        coordinator.bridge_device_id = 93
        await _poll(coordinator, mock_client, [_bridge(93)])
        assert coordinator.bridge_device_id == 93

    @pytest.mark.asyncio
    async def test_a_failed_device_list_keeps_the_known_bridge(self, coordinator, mock_client):
        coordinator.bridge_enabled = True
        coordinator.bridge_device_id = 93
        coordinator.virtual_devices = {93: _bridge(93)}
        mock_client.get_virtual_devices = AsyncMock(side_effect=OSError("down"))
        with patch.object(coordinator, "async_set_updated_data"):
            await coordinator._async_update_data()
        assert coordinator.bridge_device_id == 93

    @pytest.mark.asyncio
    async def test_a_switched_off_bridge_is_never_picked_up(self, coordinator, mock_client):
        assert coordinator.bridge_enabled is False
        await _poll(coordinator, mock_client, [_bridge(93)])
        assert coordinator.bridge_device_id is None


class TestEnsureRemembersTheChoice:
    @staticmethod
    def _coordinator():
        c = MagicMock()
        c.virtual_devices = {
            12: {"id": 12, "integration_uid": BRIDGE_UID, "integration_version": "99.0.0"}
        }
        c.bridge_device_id = None
        c.bridge_enabled = None
        return c

    @pytest.mark.asyncio
    async def test_enabled(self):
        c = self._coordinator()
        await ensure_bridge(c, True)
        assert c.bridge_enabled is True

    @pytest.mark.asyncio
    async def test_disabled(self):
        c = self._coordinator()
        await ensure_bridge(c, False)
        assert c.bridge_enabled is False
