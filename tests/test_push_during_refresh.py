"""A change pushed while a REST refresh runs must survive that refresh.

The refresh replaces the device stores with what it read, and that answer can be older than a
WebSocket frame or an MQTT state handled while the refresh still waited for its other requests.
Without care the newer value shows, flips back to the old one, and returns only with the next
frame or poll. Since push updates no longer postpone the poll, busy hubs meet this every cycle.
"""

from __future__ import annotations

import asyncio
import copy
import json
from collections.abc import Callable
from types import SimpleNamespace
from typing import Any
from unittest.mock import patch

from custom_components.sinum.api import SinumAuthError
from custom_components.sinum.coordinator import SinumCoordinator
from custom_components.sinum.mqtt import SinumMqttBridge
from custom_components.sinum.websocket import SinumWebSocketBridge

THERMOSTAT = 10


async def _coordinator(hass, mock_client) -> tuple[SinumCoordinator, list[dict[str, Any]]]:
    """Return a refreshed coordinator and a private copy of the hub's virtual device list."""
    answer = copy.deepcopy(mock_client.get_virtual_devices.return_value)
    mock_client.get_virtual_devices.side_effect = lambda *_a, **_k: copy.deepcopy(answer)
    with patch("homeassistant.helpers.frame.report_usage", return_value=None):
        coordinator = SinumCoordinator(hass, mock_client, scan_interval=30)
    await coordinator.async_refresh()
    return coordinator, answer


def _ws_frame(value: int) -> str:
    return json.dumps(
        [
            {
                "data": {
                    "type": "device_state_changed",
                    "details": "target_temperature",
                    "payload": {"class": "virtual", "id": THERMOSTAT, "target_temperature": value},
                }
            }
        ]
    )


def _mqtt_state(value: int) -> SimpleNamespace:
    payload = json.dumps({"source": "virtual", "target_temperature": value})
    return SimpleNamespace(topic=f"sinum/state/{THERMOSTAT}", payload=payload)


async def _refresh_with_push_inside(
    coordinator, mock_client, push: Callable[[], None], *, fail_after_push: bool = False
) -> None:
    """Run one refresh that has read the device lists and still waits for rooms when ``push`` runs."""
    rooms = mock_client.get_rooms.return_value
    devices_read = asyncio.Event()
    release = asyncio.Event()
    read_devices = mock_client.get_virtual_devices.side_effect

    def _devices(*args: Any, **kwargs: Any) -> list[dict[str, Any]]:
        devices_read.set()
        return read_devices(*args, **kwargs)

    async def _rooms(*_args: Any, **_kwargs: Any) -> list[dict[str, Any]]:
        await release.wait()
        if fail_after_push:
            raise SinumAuthError("token expired")
        return rooms

    mock_client.get_virtual_devices.side_effect = _devices
    mock_client.get_rooms.side_effect = _rooms
    refresh = asyncio.ensure_future(coordinator.async_refresh())
    await devices_read.wait()
    push()
    release.set()
    await refresh
    mock_client.get_virtual_devices.side_effect = read_devices
    mock_client.get_rooms.side_effect = None


def _target(coordinator: SinumCoordinator) -> Any:
    return coordinator.virtual_devices[THERMOSTAT]["target_temperature"]


async def test_a_websocket_change_during_a_refresh_survives_it(hass, mock_client):
    coordinator, _answer = await _coordinator(hass, mock_client)
    bridge = SinumWebSocketBridge(hass, mock_client, coordinator)

    await _refresh_with_push_inside(
        coordinator, mock_client, lambda: bridge._handle_payload(_ws_frame(999))
    )

    assert _target(coordinator) == 999
    assert coordinator.data["virtual"][THERMOSTAT]["target_temperature"] == 999
    await coordinator.async_shutdown()


async def test_an_mqtt_change_during_a_refresh_survives_it(hass, mock_client):
    coordinator, _answer = await _coordinator(hass, mock_client)
    bridge = SinumMqttBridge(hass, coordinator)

    await _refresh_with_push_inside(
        coordinator, mock_client, lambda: bridge._handle_state(_mqtt_state(999))
    )

    assert _target(coordinator) == 999
    await coordinator.async_shutdown()


async def test_a_change_pushed_before_a_refresh_does_not_override_its_answer(hass, mock_client):
    coordinator, answer = await _coordinator(hass, mock_client)
    bridge = SinumWebSocketBridge(hass, mock_client, coordinator)
    bridge._handle_payload(_ws_frame(999))
    # Changed on the hub later, without a frame reaching Home Assistant.
    answer[0]["target_temperature"] = 500

    await coordinator.async_refresh()

    assert _target(coordinator) == 500
    await coordinator.async_shutdown()


async def test_a_push_does_not_bring_back_a_device_the_refresh_no_longer_lists(hass, mock_client):
    coordinator, answer = await _coordinator(hass, mock_client)
    bridge = SinumWebSocketBridge(hass, mock_client, coordinator)
    answer[:] = [device for device in answer if device["id"] != THERMOSTAT]

    await _refresh_with_push_inside(
        coordinator, mock_client, lambda: bridge._handle_payload(_ws_frame(999))
    )

    assert THERMOSTAT not in coordinator.virtual_devices
    await coordinator.async_shutdown()


async def test_a_failed_refresh_does_not_keep_its_pushes_for_the_next_one(hass, mock_client):
    coordinator, answer = await _coordinator(hass, mock_client)
    bridge = SinumWebSocketBridge(hass, mock_client, coordinator)

    await _refresh_with_push_inside(
        coordinator,
        mock_client,
        lambda: bridge._handle_payload(_ws_frame(999)),
        fail_after_push=True,
    )
    assert coordinator.last_update_success is False
    answer[0]["target_temperature"] = 500
    await coordinator.async_refresh()

    assert _target(coordinator) == 500
    await coordinator.async_shutdown()
