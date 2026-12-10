"""Home Assistant bridge mixin for SinumWebSocketBridge: element changes of the bridge device."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from ._websocket_helpers import _as_int

if TYPE_CHECKING:
    from .coordinator import SinumCoordinator


def _from_bridge(payload: dict[str, Any], bridge_id: int | None) -> bool:
    return bridge_id is not None and _as_int(payload.get("device_id")) == bridge_id


def _text_pair(payload: dict[str, Any]) -> tuple[str, str] | None:
    name, value = payload.get("name"), payload.get("value")
    return (name, value) if isinstance(name, str) and isinstance(value, str) else None


def _bridge_change(payload: Any, bridge_id: int | None) -> tuple[str, str] | None:
    """(element, value) when the payload is a text change of the bridge device, else None."""
    if not isinstance(payload, dict) or not _from_bridge(payload, bridge_id):
        return None
    return _text_pair(payload)


class _WebSocketBridgeMixin:
    """The hub writes into the bridge's text elements; each change is one websocket event."""

    if TYPE_CHECKING:
        _coordinator: SinumCoordinator

    def _handle_bridge_element(self, data: dict[str, Any]) -> None:
        change = _bridge_change(data.get("payload"), self._coordinator.bridge_device_id)
        if change is not None:
            self._coordinator.dispatch_bridge_element(*change)
