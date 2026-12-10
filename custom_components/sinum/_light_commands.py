"""Colour, brightness and on/off of Sinum RGB controllers through documented commands.

``led_color``, ``white_temperature`` and ``brightness`` of an RGB controller are read-only, and
the generic ``color`` property only sets the colour of the device's widget in the Sinum app. The
LED output changes through ``POST /devices/<bus>/<id>/command/<command>`` (verified on hardware:
WTP and SBUS RGB controllers and the virtual dimmer/RGB integrator take the same commands).
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Awaitable, Callable
from typing import Any

from homeassistant.components.light import (
    ATTR_BRIGHTNESS,
    ATTR_COLOR_TEMP_KELVIN,
    ATTR_EFFECT,
    ATTR_HS_COLOR,
    EFFECT_OFF,
)
from homeassistant.exceptions import HomeAssistantError

from ._light_helpers import _hs_to_hex, _kelvin_to_hex

RgbCommand = tuple[str, dict[str, Any] | None]
CommandSender = Callable[[int, str, dict[str, Any] | None], Awaitable[dict[str, Any]]]


def _animation_name(animation: dict[str, Any]) -> str:
    return str(animation.get("name") or f"Animation {animation['id']}")


def _is_animation(item: Any) -> bool:
    return isinstance(item, dict) and "id" in item


def _user_animations(device: dict[str, Any]) -> list[dict[str, Any]]:
    raw = device.get("animations")
    return [a for a in raw if _is_animation(a)] if isinstance(raw, list) else []


def _animation_label(animation: dict[str, Any], uses: Counter[str]) -> str:
    name = _animation_name(animation)
    return name if uses[name] == 1 else f"{name} ({animation['id']})"


def animation_labels(device: dict[str, Any]) -> dict[str, int]:
    """Effect label -> id of the user animations an RGB controller can run.

    The label is the animation's name; a name used twice gets the id appended so each stays selectable.
    """
    animations = _user_animations(device)
    uses = Counter(_animation_name(a) for a in animations)
    return {_animation_label(a, uses): a["id"] for a in animations}


def active_animation_label(device: dict[str, Any]) -> str | None:
    """Label of the animation that is running now, or None (``color_mode`` is ``animation`` then)."""
    if device.get("color_mode") != "animation":
        return None
    active = device.get("active_animation")
    return next(
        (label for label, ident in animation_labels(device).items() if ident == active), None
    )


def rgb_effect_commands(device: dict[str, Any], effect: str) -> list[RgbCommand]:
    """``activate_animation`` for a named animation, ``stop_animation`` for ``off``."""
    if effect == EFFECT_OFF:
        return [("stop_animation", None)]
    animation_id = animation_labels(device).get(effect)
    if animation_id is None:
        raise HomeAssistantError(f"Unknown effect: {effect}")
    return [("activate_animation", {"activate_animation": {"id": animation_id}})]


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


def _look_commands(device: dict[str, Any], kwargs: dict[str, Any]) -> list[RgbCommand]:
    """An effect, or else the colour: an animation brings its own colours, and a colour would end it."""
    if ATTR_EFFECT in kwargs:
        return rgb_effect_commands(device, kwargs[ATTR_EFFECT])
    return rgb_color_commands(device, kwargs)


def rgb_turn_on_commands(
    device: dict[str, Any], is_on: bool, kwargs: dict[str, Any]
) -> list[RgbCommand]:
    """Commands for ``light.turn_on``; every ``set_*`` command also turns the output on."""
    commands: list[RgbCommand] = [] if is_on else [("turn_on", None)]
    commands += _look_commands(device, kwargs)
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
