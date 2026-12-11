"""Push updates (WebSocket, MQTT, camera motion) must not postpone the REST refresh.

Home Assistant's ``DataUpdateCoordinator.async_set_updated_data`` re-arms the
poll timer. A hub that sends events more often than the scan interval then
never gets its REST reconcile: removed devices, parent devices, schedules and
uptime stop refreshing (seen on a real hub: no full cycle for 30 minutes).
"""

from __future__ import annotations

import json
from datetime import timedelta
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from pytest_homeassistant_custom_component.common import async_fire_time_changed

from custom_components.sinum.coordinator import SinumCoordinator
from custom_components.sinum.mqtt import SinumMqttBridge
from custom_components.sinum.websocket import SinumWebSocketBridge

SCAN = 30
STEP = 5
DURATION = 95


async def _coordinator(hass, mock_client) -> SinumCoordinator:
    with patch("homeassistant.helpers.frame.report_usage", return_value=None):
        coordinator = SinumCoordinator(hass, mock_client, scan_interval=SCAN)
    await coordinator.async_refresh()
    remove = coordinator.async_add_listener(lambda: None)
    hass.data.setdefault("_test_unsub", []).append(remove)
    return coordinator


def _ws_frame(value: int) -> str:
    return json.dumps(
        [
            {
                "data": {
                    "type": "device_state_changed",
                    "details": "target_temperature",
                    "payload": {"class": "virtual", "id": 10, "target_temperature": value},
                }
            }
        ]
    )


async def _push_for_a_while(hass, freezer, push) -> None:
    for step in range(DURATION // STEP):
        push(step)
        freezer.tick(timedelta(seconds=STEP))
        async_fire_time_changed(hass)
        # The scheduled refresh runs as a background task; let it finish within the step.
        await hass.async_block_till_done(wait_background_tasks=True)


async def _refreshes_while_pushing(hass, freezer, coordinator, push) -> int:
    with patch.object(
        coordinator, "_async_update_data", wraps=coordinator._async_update_data
    ) as update:
        await _push_for_a_while(hass, freezer, push)
    return update.call_count


async def test_websocket_frames_do_not_postpone_the_rest_refresh(hass, freezer, mock_client):
    coordinator = await _coordinator(hass, mock_client)
    bridge = SinumWebSocketBridge(hass, mock_client, coordinator)

    count = await _refreshes_while_pushing(
        hass, freezer, coordinator, lambda step: bridge._handle_payload(_ws_frame(200 + step))
    )

    assert count >= DURATION // SCAN
    await coordinator.async_shutdown()


async def test_mqtt_states_do_not_postpone_the_rest_refresh(hass, freezer, mock_client):
    coordinator = await _coordinator(hass, mock_client)
    bridge = SinumMqttBridge(hass, coordinator)

    def push(step: int) -> None:
        payload = json.dumps({"source": "virtual", "target_temperature": 200 + step})
        bridge._handle_state(SimpleNamespace(topic="sinum/state/10", payload=payload))

    count = await _refreshes_while_pushing(hass, freezer, coordinator, push)

    assert count >= DURATION // SCAN
    await coordinator.async_shutdown()


async def test_motion_events_do_not_postpone_the_rest_refresh(hass, freezer, mock_client):
    coordinator = await _coordinator(hass, mock_client)

    count = await _refreshes_while_pushing(
        hass,
        freezer,
        coordinator,
        lambda step: coordinator.dispatch_motion_detected(5, {"timestamp": step}),
    )

    assert count >= DURATION // SCAN
    await coordinator.async_shutdown()


async def test_a_frame_still_reaches_the_listeners_at_once(hass, mock_client):
    coordinator = await _coordinator(hass, mock_client)
    bridge = SinumWebSocketBridge(hass, mock_client, coordinator)
    seen: list[int] = []
    remove = coordinator.async_add_listener(
        lambda: seen.append(coordinator.virtual_devices[10]["target_temperature"])
    )
    coordinator.last_update_success = False

    bridge._handle_payload(_ws_frame(233))

    assert seen == [233]
    assert coordinator.last_update_success is True
    assert coordinator.data["virtual"][10]["target_temperature"] == 233
    remove()
    await coordinator.async_shutdown()


class _Session:
    """aiohttp session stub: every ws_connect succeeds, the socket closes at once."""

    def __init__(self) -> None:
        self.connects = 0

    def ws_connect(self, *_args, **_kwargs):
        self.connects += 1
        ws = MagicMock()
        ws.__aenter__ = AsyncMock(return_value=ws)
        ws.__aexit__ = AsyncMock(return_value=False)
        ws.__aiter__ = lambda _self: _empty()
        return ws


async def _empty():
    return
    yield  # pragma: no cover - makes this an async generator


def _ws_bridge(hass) -> tuple[SinumWebSocketBridge, MagicMock, _Session]:
    client = MagicMock()
    client.ensure_push_auth = AsyncMock()
    client.websocket_url_with_access_token = MagicMock(return_value="ws://hub/api/v1/ws")
    client.session = _Session()
    coordinator = MagicMock()
    coordinator.async_request_refresh = AsyncMock()
    return SinumWebSocketBridge(hass, client, coordinator), coordinator, client.session


async def test_the_first_connection_does_not_refresh(hass):
    bridge, coordinator, _session = _ws_bridge(hass)

    await bridge._consume_loop()
    await hass.async_block_till_done()

    coordinator.async_request_refresh.assert_not_awaited()
    assert bridge.connect_count == 1


async def test_a_reconnection_refreshes_once(hass):
    bridge, coordinator, _session = _ws_bridge(hass)

    await bridge._consume_loop()
    await bridge._consume_loop()
    await hass.async_block_till_done()

    coordinator.async_request_refresh.assert_awaited_once()
    assert bridge.connect_count == 2


async def test_connect_count_counts_a_session_that_is_still_open(hass):
    bridge, _coordinator, session = _ws_bridge(hass)
    seen: list[int] = []

    async def receive(_ws) -> None:
        seen.append(bridge.connect_count)

    with patch.object(bridge, "_receive_messages", side_effect=receive):
        await bridge._consume_loop()

    assert session.connects == 1
    assert seen == [1]


@pytest.fixture(autouse=True)
async def _remove_listeners(hass):
    yield
    for remove in hass.data.pop("_test_unsub", []):
        remove()
