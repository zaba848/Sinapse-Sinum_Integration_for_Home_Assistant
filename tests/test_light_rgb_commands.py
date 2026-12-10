"""RGB controllers take colour, brightness and on/off as documented commands.

Hardware check (2026-12-09, firmware 1.26.0-alpha.7 and alpha.9, a WTP and an SBUS RGB controller):
``led_color``, ``white_temperature`` and ``brightness`` are read-only, and a PATCH of the generic
``color`` property only changed the colour of the device's widget (HTTP 200, ``led_color``
untouched). ``POST /devices/<bus>/<id>/command/set_color`` (and ``set_brightness``,
``set_temperature``, ``turn_on``, ``turn_off``) moved the LED output.
"""

from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock

import pytest
from homeassistant.components.light import ATTR_BRIGHTNESS, ATTR_COLOR_TEMP_KELVIN, ATTR_HS_COLOR
from homeassistant.exceptions import HomeAssistantError

from custom_components.sinum._light_commands import (
    rgb_color_commands,
    rgb_turn_on_commands,
    send_rgb_commands,
)
from custom_components.sinum.light import SinumBusRgbLight

RGB_STRIP = {"led_strip_type": "rgb"}
RGBWW_STRIP = {"led_strip_type": "rgbww"}


class TestColorCommands:
    def test_hs_colour_is_a_set_color_command(self):
        assert rgb_color_commands(RGB_STRIP, {ATTR_HS_COLOR: (240.0, 100.0)}) == [
            ("set_color", {"set_color": ["#0000FF"]})
        ]

    def test_no_colour_asked_for_means_no_command(self):
        assert rgb_color_commands(RGB_STRIP, {}) == []

    def test_kelvin_on_a_plain_rgb_strip_is_mixed_from_colours(self):
        [(command, body)] = rgb_color_commands(RGB_STRIP, {ATTR_COLOR_TEMP_KELVIN: 3000})
        assert command == "set_color"
        assert body["set_color"][0].startswith("#")

    @pytest.mark.parametrize("device", [RGBWW_STRIP, {"led_strip_type": "rgbw"}, {}])
    def test_kelvin_on_a_strip_with_white_is_set_temperature(self, device):
        assert rgb_color_commands(device, {ATTR_COLOR_TEMP_KELVIN: 4000}) == [
            ("set_temperature", {"set_temperature": [4000]})
        ]

    def test_hs_colour_wins_over_kelvin(self):
        commands = rgb_color_commands(
            RGB_STRIP, {ATTR_HS_COLOR: (0.0, 100.0), ATTR_COLOR_TEMP_KELVIN: 3000}
        )
        assert commands == [("set_color", {"set_color": ["#FF0000"]})]

    def test_a_missing_strip_type_is_not_an_error(self):
        assert (
            rgb_color_commands({"led_strip_type": None}, {ATTR_COLOR_TEMP_KELVIN: 3000})[0][0]
            == "set_temperature"
        )


class TestTurnOnCommands:
    def test_plain_turn_on_of_an_off_light(self):
        assert rgb_turn_on_commands({}, False, {}) == [("turn_on", None)]

    def test_plain_turn_on_of_a_light_that_is_on_still_sends_turn_on(self):
        assert rgb_turn_on_commands({}, True, {}) == [("turn_on", None)]

    def test_an_off_light_is_switched_on_before_the_colour(self):
        commands = rgb_turn_on_commands(RGB_STRIP, False, {ATTR_HS_COLOR: (120.0, 100.0)})
        assert commands == [("turn_on", None), ("set_color", {"set_color": ["#00FF00"]})]

    def test_a_light_that_is_on_needs_only_the_colour(self):
        commands = rgb_turn_on_commands(RGB_STRIP, True, {ATTR_HS_COLOR: (120.0, 100.0)})
        assert commands == [("set_color", {"set_color": ["#00FF00"]})]

    def test_brightness_is_a_percentage(self):
        assert rgb_turn_on_commands({}, True, {ATTR_BRIGHTNESS: 128}) == [
            ("set_brightness", {"set_brightness": [50]})
        ]

    def test_brightness_never_drops_below_one_percent(self):
        assert rgb_turn_on_commands({}, True, {ATTR_BRIGHTNESS: 1}) == [
            ("set_brightness", {"set_brightness": [1]})
        ]

    def test_colour_then_brightness(self):
        commands = rgb_turn_on_commands(
            RGB_STRIP, True, {ATTR_HS_COLOR: (0.0, 100.0), ATTR_BRIGHTNESS: 255}
        )
        assert [name for name, _ in commands] == ["set_color", "set_brightness"]


class TestSendCommands:
    @pytest.mark.asyncio
    async def test_answers_are_merged_into_the_store_in_order(self):
        send = AsyncMock(side_effect=[{"state": True}, {"led_color": "#ff0000"}])
        store = {5: {"state": False, "name": "RGB"}}
        await send_rgb_commands(
            send, store, 5, [("turn_on", None), ("set_color", {"set_color": ["#FF0000"]})], "x"
        )
        assert store[5] == {"state": True, "name": "RGB", "led_color": "#ff0000"}
        assert [c.args for c in send.await_args_list] == [
            (5, "turn_on", None),
            (5, "set_color", {"set_color": ["#FF0000"]}),
        ]

    @pytest.mark.asyncio
    async def test_nothing_to_do_answer_leaves_the_store_alone(self):
        store = {5: {"state": True}}
        await send_rgb_commands(AsyncMock(return_value={}), store, 5, [("turn_on", None)], "x")
        assert store == {5: {"state": True}}

    @pytest.mark.asyncio
    async def test_a_device_missing_from_the_store_is_not_an_error(self):
        await send_rgb_commands(
            AsyncMock(return_value={"state": True}), {}, 5, [("turn_on", None)], "x"
        )

    @pytest.mark.asyncio
    async def test_failure_becomes_a_home_assistant_error(self):
        send = AsyncMock(side_effect=RuntimeError("boom"))
        with pytest.raises(HomeAssistantError, match="Cannot turn on: boom"):
            await send_rgb_commands(send, {5: {}}, 5, [("turn_on", None)], "Cannot turn on")


def _light(bus: str, device: dict | None = None):
    base = {"id": 9, "name": "RGB", "state": False, "led_strip_type": "rgb"}
    devices = {9: {**base, **(device or {})}}
    coordinator = MagicMock()
    coordinator.wtp_devices = devices if bus == "wtp" else {}
    coordinator.sbus_devices = devices if bus == "sbus" else {}
    coordinator.client.command_device = AsyncMock(return_value={})
    entity = SinumBusRgbLight(coordinator, 9, "entry", bus)
    entity.hass = MagicMock()
    entity.async_write_ha_state = MagicMock()
    return entity, coordinator, devices


@pytest.mark.parametrize("bus", ["wtp", "sbus"])
class TestBusRgbLightCommands:
    @pytest.mark.asyncio
    async def test_colour_goes_through_set_color_not_a_patch_of_color(self, bus):
        entity, coordinator, _ = _light(bus)
        await entity.async_turn_on(**{ATTR_HS_COLOR: (240.0, 100.0)})
        calls = [c.args for c in coordinator.client.command_device.await_args_list]
        assert calls == [
            (bus, 9, "turn_on", None),
            (bus, 9, "set_color", {"set_color": ["#0000FF"]}),
        ]
        coordinator.client.patch_wtp_device.assert_not_called()
        coordinator.client.patch_sbus_device.assert_not_called()

    @pytest.mark.asyncio
    async def test_the_scene_api_is_not_used(self, bus):
        entity, coordinator, _ = _light(bus)
        await entity.async_turn_on(**{ATTR_BRIGHTNESS: 200})
        coordinator.client.get_or_create_scene.assert_not_called()
        coordinator.client.patch_scene_lua.assert_not_called()

    @pytest.mark.asyncio
    async def test_brightness_while_on_is_a_single_command(self, bus):
        entity, coordinator, _ = _light(bus, {"state": True})
        await entity.async_turn_on(**{ATTR_BRIGHTNESS: 128})
        coordinator.client.command_device.assert_awaited_once_with(
            bus, 9, "set_brightness", {"set_brightness": [50]}
        )

    @pytest.mark.asyncio
    async def test_white_temperature_on_a_strip_with_white(self, bus):
        entity, coordinator, _ = _light(bus, {"state": True, "led_strip_type": "rgbww"})
        await entity.async_turn_on(**{ATTR_COLOR_TEMP_KELVIN: 2700})
        coordinator.client.command_device.assert_awaited_once_with(
            bus, 9, "set_temperature", {"set_temperature": [2700]}
        )

    @pytest.mark.asyncio
    async def test_turn_off(self, bus):
        entity, coordinator, _ = _light(bus, {"state": True})
        await entity.async_turn_off()
        coordinator.client.command_device.assert_awaited_once_with(bus, 9, "turn_off", None)
        entity.async_write_ha_state.assert_called_once()

    @pytest.mark.asyncio
    async def test_the_answer_updates_the_state(self, bus):
        entity, coordinator, devices = _light(bus)
        coordinator.client.command_device.return_value = {"state": True, "led_color": "#0000ff"}
        await entity.async_turn_on(**{ATTR_HS_COLOR: (240.0, 100.0)})
        assert devices[9]["state"] is True
        assert entity.is_on is True
        assert devices[9]["led_color"] == "#0000ff"

    @pytest.mark.asyncio
    async def test_hub_error_is_reported(self, bus):
        entity, coordinator, _ = _light(bus)
        coordinator.client.command_device.side_effect = RuntimeError("offline")
        with pytest.raises(HomeAssistantError, match="Cannot turn on: offline"):
            await entity.async_turn_on()
        entity.async_write_ha_state.assert_not_called()


class TestUnsupportedBus:
    @pytest.mark.asyncio
    async def test_a_bus_without_commands_is_refused_clearly(self):
        entity, _, _ = _light("wtp")
        entity._bus = "modbus"
        with pytest.raises(HomeAssistantError, match="unsupported bus for RGB commands: modbus"):
            await entity.async_turn_off()
