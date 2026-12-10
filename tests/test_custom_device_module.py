"""Custom device module (bus ``custom_device_module``, Sinum API 1.26): client, coordinator, websocket.

REST path ``/devices/custom-device-module``, websocket class ``custom_device_module``. Its devices are not in
rooms (``room_id`` and ``parent_id`` are null on the lab boards); each carries ``custom_device_id`` and ``uuid``.
"""

from __future__ import annotations

import json as _json
from contextlib import asynccontextmanager
from unittest.mock import AsyncMock, MagicMock, patch

import aiohttp
import pytest

from custom_components.sinum._bus_registry import bus_command_method, bus_patch_method, bus_store
from custom_components.sinum._websocket_helpers import _device_class
from custom_components.sinum.api import SinumClient, SinumNotSupportedError
from custom_components.sinum.coordinator import SinumCoordinator
from custom_components.sinum.diagnostics import async_get_config_entry_diagnostics
from custom_components.sinum.lifecycle import cleanup_stale_entities
from custom_components.sinum.websocket import SinumWebSocketBridge

BASE = "http://10.0.1.1"


def _device(device_id=64, type_="relay", **extra):
    return {
        "id": device_id,
        "type": type_,
        "name": f"Relay {device_id}",
        "room_id": None,
        "parent_id": None,
        "custom_device_id": 55,
        "uuid": "relay-module",
        "state": False,
        **extra,
    }


@asynccontextmanager
async def _fake_timeout(*args, **kwargs):
    yield


def _response(status: int, data: object = None) -> MagicMock:
    resp = MagicMock()
    resp.status = status
    resp.read = AsyncMock(return_value=_json.dumps(data if data is not None else {}).encode())
    return resp


def _client(*responses: MagicMock) -> tuple[SinumClient, MagicMock]:
    session = MagicMock(spec=aiohttp.ClientSession)
    session.request = AsyncMock(side_effect=list(responses))
    return SinumClient("10.0.1.1", session, api_token="tok"), session


class TestClient:
    async def test_list(self):
        client, session = _client(_response(200, {"data": [_device(64), _device(65)]}))
        with patch("custom_components.sinum.api.asyncio.timeout", _fake_timeout):
            assert [d["id"] for d in await client.get_cdm_devices()] == [64, 65]
        assert session.request.await_args.args[:2] == (
            "GET",
            f"{BASE}/api/v1/devices/custom-device-module",
        )

    async def test_get_one(self):
        client, session = _client(_response(200, {"data": _device(64)}))
        with patch("custom_components.sinum.api.asyncio.timeout", _fake_timeout):
            assert (await client.get_cdm_device(64))["uuid"] == "relay-module"
        assert session.request.await_args.args[:2] == (
            "GET",
            f"{BASE}/api/v1/devices/custom-device-module/64",
        )

    async def test_patch(self):
        client, session = _client(_response(200, {"data": _device(64, state=True)}))
        with patch("custom_components.sinum.api.asyncio.timeout", _fake_timeout):
            result = await client.patch_cdm_device(64, {"state": True})
        call = session.request.await_args
        assert call.args[:2] == ("PATCH", f"{BASE}/api/v1/devices/custom-device-module/64")
        assert call.kwargs["json"] == {"state": True}
        assert result["state"] is True

    async def test_firmware_without_the_module_is_not_supported(self):
        client, _ = _client(_response(404))
        with (
            patch("custom_components.sinum.api.asyncio.timeout", _fake_timeout),
            pytest.raises(SinumNotSupportedError),
        ):
            await client.get_cdm_devices()

    async def test_command_url_uses_hyphens(self):
        client, session = _client(_response(200, {"data": _device(64, state=True)}))
        with patch("custom_components.sinum.api.asyncio.timeout", _fake_timeout):
            await client.command_device("custom_device_module", 64, "turn_on")
        call = session.request.await_args
        assert call.args[:2] == (
            "POST",
            f"{BASE}/api/v1/devices/custom-device-module/64/command/turn_on",
        )

    async def test_legacy_command_fallback_uses_hyphens(self):
        client, session = _client(_response(404), _response(200, {"data": _device(64)}))
        with patch("custom_components.sinum.api.asyncio.timeout", _fake_timeout):
            await client.command_device("custom_device_module", 64, "stop")
        assert session.request.await_args.args[:2] == (
            "PATCH",
            f"{BASE}/api/v1/devices/custom-device-module/64",
        )


class TestRegistry:
    def _coordinator(self):
        coordinator = MagicMock()
        coordinator.cdm_devices = {64: _device()}
        return coordinator

    def test_store(self):
        coordinator = self._coordinator()
        assert bus_store(coordinator, "custom_device_module") is coordinator.cdm_devices

    def test_patch_and_command_methods(self):
        coordinator = self._coordinator()
        assert bus_patch_method(coordinator, "custom_device_module") is (
            coordinator.client.patch_cdm_device
        )
        assert bus_command_method(coordinator, "custom_device_module") is not None

    def test_websocket_class_routes_to_the_bus(self):
        assert _device_class("custom_device_module") == "custom_device_module"
        assert _device_class("Custom_Device_Module") == "custom_device_module"


class TestCoordinator:
    def _make(self, mock_client):
        hass = MagicMock()
        with patch("homeassistant.helpers.frame.report_usage", return_value=None):
            return SinumCoordinator(hass, mock_client, scan_interval=30)

    async def test_devices_are_stored_by_id(self, mock_client):
        mock_client.get_cdm_devices = AsyncMock(return_value=[_device(64), _device(65)])
        coordinator = self._make(mock_client)
        data = await coordinator._async_update_data()
        assert sorted(coordinator.cdm_devices) == [64, 65]
        assert data["custom_device_module"] is coordinator.cdm_devices

    async def test_firmware_without_the_module_leaves_the_store_empty(self, mock_client):
        mock_client.get_cdm_devices = AsyncMock(side_effect=SinumNotSupportedError("404"))
        coordinator = self._make(mock_client)
        await coordinator._async_update_data()
        assert coordinator.cdm_devices == {}

    async def test_device_that_disappears_is_reported_as_removed(self, mock_client):
        mock_client.get_cdm_devices = AsyncMock(return_value=[_device(64), _device(65)])
        coordinator = self._make(mock_client)
        await coordinator._async_update_data()
        mock_client.get_cdm_devices = AsyncMock(return_value=[_device(65)])
        await coordinator._async_update_data()
        assert coordinator.removed_ids["custom_device_module"] == frozenset({64})


class TestWebsocket:
    def test_state_change_updates_the_store(self):
        coordinator = MagicMock()
        coordinator.virtual_devices = {}
        coordinator.cdm_devices = {64: _device(64)}
        coordinator.data = {"custom_device_module": coordinator.cdm_devices}
        bridge = SinumWebSocketBridge(MagicMock(), MagicMock(), coordinator)
        payload = [
            {
                "data": {
                    "type": "device_state_changed",
                    "payload": {"class": "custom_device_module", "id": 64, "state": True},
                }
            }
        ]
        bridge._handle_payload(_json.dumps(payload))
        assert coordinator.cdm_devices[64]["state"] is True
        coordinator.async_set_updated_data.assert_called_once()


class TestDiagnostics:
    async def test_devices_and_count_are_listed(self):
        from tests.test_diagnostics import _make_coordinator, _make_entry

        coordinator = _make_coordinator()
        coordinator.cdm_devices = {64: _device(64), 65: _device(65)}
        coordinator.slink_devices = {}
        coordinator.modbus_devices = {}
        coordinator.ocpp_devices = {}
        result = await async_get_config_entry_diagnostics(
            MagicMock(), _make_entry({"host": "h"}, coordinator)
        )
        assert result["cdm_count"] == 2
        assert sorted(result["cdm_devices"]) == ["64", "65"]


class TestStaleCleanup:
    async def test_removed_device_entities_are_cleaned_by_the_bus_prefix(self):
        entry = MagicMock()
        entry.unique_id = "entry1_custom_device_module_64"
        entry.entity_id = "switch.relay_64"
        registry = MagicMock()
        registry.entities.get_entries_for_config_entry_id.return_value = [entry]
        with (
            patch("custom_components.sinum.lifecycle.er.async_get", return_value=registry),
            patch("custom_components.sinum.lifecycle.dr.async_get", return_value=MagicMock()),
        ):
            await cleanup_stale_entities(
                MagicMock(), "entry1", {"custom_device_module": frozenset({64})}
            )
        registry.async_remove.assert_called_once_with("switch.relay_64")
