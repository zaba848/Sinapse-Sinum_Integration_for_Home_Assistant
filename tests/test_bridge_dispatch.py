"""Hub -> Home Assistant: element changes of the bridge device travel over the websocket."""

from __future__ import annotations

from unittest.mock import MagicMock

from custom_components.sinum.coordinator import SinumCoordinator
from custom_components.sinum.websocket import SinumWebSocketBridge

ELEMENT_EVENT = "custom_device_element_state_changed"


def _frame(device_id=93, name="event", value="v", evt_type=ELEMENT_EVENT):
    return {
        "data": {
            "details": "value",
            "payload": {"device_id": device_id, "name": name, "uuid": "u", "value": value},
            "type": evt_type,
        }
    }


def _coordinator(bridge_id=93):
    c = MagicMock()
    c.bridge_device_id = bridge_id
    c.virtual_devices = {}
    c.data = {}
    return c


def _ws(coordinator):
    return SinumWebSocketBridge(MagicMock(), MagicMock(), coordinator)


class TestWebsocketRouting:
    def test_bridge_element_change_reaches_the_coordinator(self):
        coordinator = _coordinator()
        assert _ws(coordinator)._handle_event(_frame(name="status", value="#1 ok")) is False
        coordinator.dispatch_bridge_element.assert_called_once_with("status", "#1 ok")
        coordinator.async_set_updated_data.assert_not_called()

    def test_other_custom_devices_are_ignored(self):
        coordinator = _coordinator()
        _ws(coordinator)._handle_event(_frame(device_id=7))
        coordinator.dispatch_bridge_element.assert_not_called()

    def test_without_a_bridge_everything_is_ignored(self):
        coordinator = _coordinator(bridge_id=None)
        _ws(coordinator)._handle_event(_frame())
        coordinator.dispatch_bridge_element.assert_not_called()

    def test_malformed_frames_are_ignored(self):
        coordinator = _coordinator()
        bridge = _ws(coordinator)
        bridge._handle_event({"data": {"type": ELEMENT_EVENT, "payload": "x"}})
        bridge._handle_event(_frame(name=None))
        bridge._handle_event(_frame(value=None))
        coordinator.dispatch_bridge_element.assert_not_called()

    def test_other_frames_still_take_their_normal_path(self):
        coordinator = _coordinator()
        assert _ws(coordinator)._handle_event(_frame(evt_type="something_else")) is False
        coordinator.dispatch_bridge_element.assert_not_called()


class TestCoordinatorDispatch:
    def _real(self):
        c = SinumCoordinator.__new__(SinumCoordinator)
        c.bridge_device_id = 93
        c.virtual_devices = {93: {"id": 93, "elements": [{"name": "status", "value": ""}]}}
        c._bridge_listeners = []
        return c

    def test_patches_the_store_and_calls_listeners(self):
        c = self._real()
        seen: list[tuple[str, str]] = []
        c.add_bridge_listener(lambda name, value: seen.append((name, value)))
        c.dispatch_bridge_element("status", "#2 notify ok: info")
        assert c.virtual_devices[93]["elements"][0]["value"] == "#2 notify ok: info"
        assert seen == [("status", "#2 notify ok: info")]

    def test_unsubscribe_stops_the_calls(self):
        c = self._real()
        seen: list[str] = []
        remove = c.add_bridge_listener(lambda name, value: seen.append(value))
        remove()
        remove()  # a second call is harmless
        c.dispatch_bridge_element("status", "x")
        assert seen == []

    def test_a_missing_bridge_in_the_store_still_notifies(self):
        c = self._real()
        c.virtual_devices = {}
        seen: list[str] = []
        c.add_bridge_listener(lambda name, value: seen.append(value))
        c.dispatch_bridge_element("event", "{}")
        assert seen == ["{}"]

    def test_a_failing_listener_does_not_stop_the_others(self, caplog):
        # an exception here would end the websocket session and drop the rest of the frame
        c = self._real()
        seen: list[str] = []

        def broken(name: str, value: str) -> None:
            raise RuntimeError("listener bug")

        c.add_bridge_listener(broken)
        c.add_bridge_listener(lambda name, value: seen.append(value))
        c.dispatch_bridge_element("event", "{}")
        assert seen == ["{}"]
        assert "listener bug" in caplog.text
