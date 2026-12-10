"""Colour, brightness and on/off of Sinum RGB controllers through documented commands.

``led_color``, ``white_temperature`` and ``brightness`` of an RGB controller are read-only, and
the generic ``color`` property only sets the colour of the device's widget in the Sinum app. The
LED output changes through ``POST /devices/<bus>/<id>/command/<command>`` (verified on hardware:
WTP and SBUS RGB controllers and the virtual dimmer/RGB integrator take the same commands).
"""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from typing import Any

from homeassistant.components.light import ATTR_BRIGHTNESS, ATTR_COLOR_TEMP_KELVIN, ATTR_HS_COLOR
from homeassistant.exceptions import HomeAssistantError

from ._light_helpers import _hs_to_hex, _kelvin_to_hex

RgbCommand = tuple[str, dict[str, Any] | None]
CommandSender = Callable[[int, str, dict[str, Any] | None], Awaitable[dict[str, Any]]]


def rgb_color_commands(device: dict[str, Any], kwargs: dict[str, Any]) -> list[RgbCommand]:
    """Commands that set the colour (or white temperature) asked for by a ``turn_on`` call."""
    if ATTR_HS_COLOR in kwargs:
        hue, saturation = kwargs[ATTR_HS_COLOR]
        return [("set_color", {"set_color": [_hs_to_hex(hue, saturation)]})]
    if ATTR_COLOR_TEMP_KELVIN not in kwargs:
        return []
    kelvin = kwargs[ATTR_COLOR_TEMP_KELVIN]
    if str(device.get("led_strip_type", "")).lower() == "rgb":
        # a plain RGB strip has no white channel: the temperature is mixed from colours
        return [("set_color", {"set_color": [_kelvin_to_hex(kelvin)]})]
    return [("set_temperature", {"set_temperature": [kelvin]})]


def rgb_turn_on_commands(
    device: dict[str, Any], is_on: bool, kwargs: dict[str, Any]
) -> list[RgbCommand]:
    """Commands for ``light.turn_on``; every ``set_*`` command also turns the output on."""
    commands: list[RgbCommand] = [] if is_on else [("turn_on", None)]
    commands += rgb_color_commands(device, kwargs)
    if ATTR_BRIGHTNESS in kwargs:
        level = max(1, round(kwargs[ATTR_BRIGHTNESS] / 255 * 100))
        commands.append(("set_brightness", {"set_brightness": [level]}))
    return commands or [("turn_on", None)]


async def send_rgb_commands(
    send: CommandSender,
    store: dict[int, dict[str, Any]],
    device_id: int,
    commands: list[RgbCommand],
    err_msg: str,
) -> None:
    """Run the commands in order and keep the answers (the updated device) in the store."""
    try:
        for command, body in commands:
            updated = await send(device_id, command, body)
            device = store.get(device_id)
            if device is not None:
                device.update(updated)
    except Exception as err:
        raise HomeAssistantError(f"{err_msg}: {err}") from err
