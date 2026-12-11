"""Commands Home Assistant sends through the bridge custom device on the hub."""

from __future__ import annotations

import json
from collections.abc import Sequence
from typing import TYPE_CHECKING, Any

from homeassistant.exceptions import HomeAssistantError

from .api import SinumAuthError, SinumClient, SinumConnectionError, SinumNotSupportedError
from .const import BRIDGE_COMMAND_CALL, BRIDGE_COMMAND_NOTIFY, DEFAULT_NOTIFICATION_TITLE

if TYPE_CHECKING:  # pragma: no cover
    from .coordinator import SinumCoordinator

# Only a HomeAssistantError shows its message and can be skipped with continue_on_error.
_BRIDGE_ERRORS = (SinumAuthError, SinumConnectionError, SinumNotSupportedError)


async def _bridge_command(
    coordinator: SinumCoordinator, command: str, payload: dict[str, Any], failure: str
) -> None:
    """POST /devices/virtual/<bridge>/command/<command> with the payload as one JSON string.

    The hub answers 200 before the Lua handler has run, so the outcome shows in the bridge status
    element (and its sensor), not here.
    """
    bridge_id = coordinator.bridge_device_id
    if bridge_id is None:
        raise HomeAssistantError("The Home Assistant bridge is not installed on this hub")
    body = {command: json.dumps(payload, ensure_ascii=False)}
    try:
        await coordinator.client.command_device("virtual", bridge_id, command, body)
    except _BRIDGE_ERRORS as err:
        raise HomeAssistantError(f"{failure}: {err}") from err


async def _send_over_rest(client: SinumClient, title: str, message: str) -> None:
    try:
        await client.send_notification(title=title, message=message)
    except SinumNotSupportedError as err:
        raise HomeAssistantError(
            "This hub has no REST endpoint for push notifications; firmware 1.26 sends them "
            "through the Home Assistant bridge (turn it on in the options or call "
            "sinum.install_bridge)"
        ) from err
    except (SinumAuthError, SinumConnectionError) as err:
        raise HomeAssistantError(f"Could not send the notification: {err}") from err


async def _send_without_bridge(
    coordinator: SinumCoordinator, title: str, message: str, users: Sequence[int] | None
) -> None:
    if users:
        raise HomeAssistantError(
            "Sending to chosen users needs the Home Assistant bridge on the hub; "
            "without it the message would go to everyone"
        )
    await _send_over_rest(coordinator.client, title, message)


async def send_hub_notification(
    coordinator: SinumCoordinator,
    title: str,
    message: str,
    *,
    level: str = "info",
    users: Sequence[int] | None = None,
) -> None:
    """Push a notification: through the bridge when it is installed, else over the REST endpoint."""
    title = title or DEFAULT_NOTIFICATION_TITLE
    if coordinator.bridge_device_id is None:
        await _send_without_bridge(coordinator, title, message, users)
        return
    payload: dict[str, Any] = {"title": title, "message": message, "level": level}
    if users:
        payload["users"] = list(users)
    await _bridge_command(
        coordinator, BRIDGE_COMMAND_NOTIFY, payload, "Could not send the notification"
    )


async def call_hub_function(coordinator: SinumCoordinator, function: str, argument: Any) -> None:
    """Run a function of the bridge's ``ha_functions`` Lua extension on the hub."""
    payload: dict[str, Any] = {"function": function}
    if argument is not None:
        payload["argument"] = argument
    await _bridge_command(
        coordinator, BRIDGE_COMMAND_CALL, payload, "Could not call the hub function"
    )
