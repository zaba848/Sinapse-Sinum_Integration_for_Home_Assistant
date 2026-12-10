"""Light effects of WTP and SBUS RGB controllers: the controller's user animations.

Checked on lab boards (API 1.26.0): ``activate_animation {"id": n}`` sets ``active_animation`` to n and
``color_mode`` to ``animation``; ``stop_animation`` clears both and returns to the previous mode.
"""

from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock

import pytest
from homeassistant.components.light import (
    ATTR_BRIGHTNESS,
    ATTR_EFFECT,
    ATTR_HS_COLOR,
    EFFECT_OFF,
    LightEntityFeature,
)
from homeassistant.exceptions import HomeAssistantError

from custom_components.sinum._light_commands import (
    active_animation_label,
    animation_labels,
    rgb_effect_commands,
    rgb_turn_on_commands,
)
from custom_components.sinum.light_rgb import SinumBusRgbLight

ANIMATIONS = [
    {"id": 1, "style": "aurora", "name": "Aurora"},
    {"id": 5, "style": "ocean", "name": "Ocean"},
]


def _device(**extra):
    base = {
        "id": 4,
        "type": "rgb_controller",
        "name": "RGB",
        "state": True,
        "color_mode": "temperature",
        "active_animation": None,
        "animations": ANIMATIONS,
    }
    return {**base, **extra}


def _entity(bus="wtp", **extra):
    coordinator = MagicMock()
    coordinator.wtp_devices = {4: _device(**extra)} if bus == "wtp" else {}
    coordinator.sbus_devices = {4: _device(**extra)} if bus == "sbus" else {}
    coordinator.client.command_device = AsyncMock(return_value={})
    entity = SinumBusRgbLight(coordinator, 4, "entry", bus)
    entity.hass = MagicMock()
    entity.async_write_ha_state = MagicMock()
    return entity, coordinator


def _sent(coordinator):
    return [c.args for c in coordinator.client.command_device.await_args_list]


class TestLabels:
    def test_names_of_the_user_animations(self):
        assert animation_labels(_device()) == {"Aurora": 1, "Ocean": 5}

    def test_a_repeated_name_gets_the_id(self):
        device = _device(animations=[{"id": 1, "name": "Mix"}, {"id": 2, "name": "Mix"}])
        assert animation_labels(device) == {"Mix (1)": 1, "Mix (2)": 2}

    def test_an_unnamed_animation_is_named_by_its_id(self):
        assert animation_labels(_device(animations=[{"id": 3}])) == {"Animation 3": 3}

    @pytest.mark.parametrize("raw", [None, "x", 5, [], [None, "x", {"name": "no id"}]])
    def test_no_usable_animations(self, raw):
        assert animation_labels(_device(animations=raw)) == {}

    def test_active_label_in_animation_mode(self):
        device = _device(color_mode="animation", active_animation=5)
        assert active_animation_label(device) == "Ocean"

    def test_no_active_label_in_another_mode(self):
        assert active_animation_label(_device(color_mode="rgb", active_animation=5)) is None

    def test_unknown_active_id(self):
        assert active_animation_label(_device(color_mode="animation", active_animation=99)) is None


class TestCommands:
    def test_activate(self):
        assert rgb_effect_commands(_device(), "Ocean") == [
            ("activate_animation", {"activate_animation": {"id": 5}})
        ]

    def test_off_stops(self):
        assert rgb_effect_commands(_device(), EFFECT_OFF) == [("stop_animation", None)]

    def test_unknown_effect(self):
        with pytest.raises(HomeAssistantError, match="Unknown effect: Nope"):
            rgb_effect_commands(_device(), "Nope")

    def test_effect_replaces_the_colour(self):
        commands = rgb_turn_on_commands(
            _device(), True, {ATTR_EFFECT: "Aurora", ATTR_HS_COLOR: (0.0, 100.0)}
        )
        assert [c[0] for c in commands] == ["activate_animation"]

    def test_effect_keeps_brightness_and_switches_on(self):
        commands = rgb_turn_on_commands(
            _device(), False, {ATTR_EFFECT: "Aurora", ATTR_BRIGHTNESS: 128}
        )
        assert [c[0] for c in commands] == ["turn_on", "activate_animation", "set_brightness"]


class TestEntity:
    def test_feature_and_list(self):
        entity, _ = _entity()
        assert entity.supported_features == LightEntityFeature.EFFECT
        assert entity.effect_list == ["Aurora", "Ocean", EFFECT_OFF]

    def test_no_animations_no_effects(self):
        entity, _ = _entity(animations=[])
        assert entity.supported_features == LightEntityFeature(0)
        assert entity.effect_list is None
        assert entity.effect is None

    def test_effect_off_while_no_animation_runs(self):
        entity, _ = _entity()
        assert entity.effect == EFFECT_OFF

    def test_effect_is_the_running_animation(self):
        entity, _ = _entity(color_mode="animation", active_animation=1)
        assert entity.effect == "Aurora"

    @pytest.mark.asyncio
    @pytest.mark.parametrize("bus", ["wtp", "sbus"])
    async def test_turn_on_with_effect(self, bus):
        entity, coordinator = _entity(bus)
        await entity.async_turn_on(**{ATTR_EFFECT: "Ocean"})
        assert _sent(coordinator) == [
            (bus, 4, "activate_animation", {"activate_animation": {"id": 5}})
        ]

    @pytest.mark.asyncio
    async def test_effect_off_stops_the_animation(self):
        entity, coordinator = _entity(color_mode="animation", active_animation=1)
        await entity.async_turn_on(**{ATTR_EFFECT: EFFECT_OFF})
        assert _sent(coordinator) == [("wtp", 4, "stop_animation", None)]

    @pytest.mark.asyncio
    async def test_the_answer_updates_the_state(self):
        entity, coordinator = _entity()
        coordinator.client.command_device.return_value = {
            "color_mode": "animation",
            "active_animation": 5,
        }
        await entity.async_turn_on(**{ATTR_EFFECT: "Ocean"})
        assert entity.effect == "Ocean"

    @pytest.mark.asyncio
    async def test_unknown_effect_sends_nothing(self):
        entity, coordinator = _entity()
        with pytest.raises(HomeAssistantError, match="Unknown effect"):
            await entity.async_turn_on(**{ATTR_EFFECT: "Nope"})
        coordinator.client.command_device.assert_not_awaited()
