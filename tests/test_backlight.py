"""Backlight settings of WTP / SBUS devices: mode select, brightness number, idle/active colour lights.

The hub (API 1.26.0) reports ``backlight_mode``, ``backlight_brightness``, ``backlight_idle_color`` and
``backlight_active_color`` on devices labelled ``has_backlight``. The generic ``color`` is the widget colour
in the Sinum app and stays a separate light ("kolor kafelka").
"""

from __future__ import annotations

import json
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock

import pytest
from homeassistant.components.light import ATTR_HS_COLOR
from homeassistant.exceptions import HomeAssistantError

from custom_components.sinum import light as light_platform
from custom_components.sinum import number as number_platform
from custom_components.sinum import select as select_platform
from custom_components.sinum._backlight import (
    BACKLIGHT_MODES,
    SinumBacklightBrightness,
    SinumBacklightModeSelect,
    backlight_devices,
    bus_store,
    has_backlight,
)
from custom_components.sinum.light_button import WIDGET_COLOR_KEY, SinumButtonLight

_COMPONENT = Path(__file__).parents[1] / "custom_components" / "sinum"


def _device(**extra):
    base = {
        "id": 7,
        "type": "relay",
        "name": "Relay",
        "labels": ["has_backlight"],
        "backlight_mode": "fixed",
        "backlight_brightness": 40,
        "backlight_idle_color": "#112233",
        "backlight_active_color": "#ff8800",
    }
    return {**base, **extra}


def _coordinator(*, wtp=None, sbus=None):
    c = MagicMock()
    c.wtp_devices = wtp or {}
    c.sbus_devices = sbus or {}
    c.client.patch_wtp_device = AsyncMock(return_value={})
    c.client.patch_sbus_device = AsyncMock(return_value={})
    c.client.get_variables = AsyncMock(return_value=[])
    return c


def _wire(entity):
    entity.hass = MagicMock()
    entity.async_write_ha_state = MagicMock()
    return entity


class TestDiscovery:
    def test_has_backlight_label(self):
        assert has_backlight({"labels": ["has_backlight"]})
        assert has_backlight({"labels": ["HAS_BACKLIGHT"]})

    def test_has_backlight_absent(self):
        assert not has_backlight({"labels": ["has_touch"]})
        assert not has_backlight({})
        assert not has_backlight({"labels": "has_backlight"})

    def test_devices_of_both_buses(self):
        c = _coordinator(
            wtp={1: _device(), 2: _device(labels=[])}, sbus={3: _device(), 4: {"labels": None}}
        )
        assert sorted(backlight_devices(c)) == [("sbus", 3), ("wtp", 1)]

    def test_no_devices(self):
        assert list(backlight_devices(_coordinator())) == []

    def test_unknown_bus_falls_back_to_sbus_store(self):
        c = _coordinator(sbus={3: _device()})
        assert bus_store(c, "nope") is c.sbus_devices


class TestModeSelect:
    def _make(self, bus="wtp", **extra):
        store = {7: _device(**extra)}
        c = _coordinator(**{bus: store})
        return _wire(SinumBacklightModeSelect(c, 7, "entry", bus)), c

    def test_identity(self):
        entity, _ = self._make()
        assert entity.unique_id == "entry_wtp_7_backlight_mode"
        assert entity.translation_key == "backlight_mode"
        assert entity.options == BACKLIGHT_MODES == ["auto", "fixed", "off"]
        assert entity.entity_category.value == "config"
        assert entity.device_info["identifiers"] == {("sinum", "entry_wtp_7")}

    def test_current_option(self):
        entity, _ = self._make(backlight_mode="auto")
        assert entity.current_option == "auto"

    def test_current_option_unknown(self):
        entity, _ = self._make()
        entity._device.pop("backlight_mode")
        assert entity.current_option is None

    @pytest.mark.asyncio
    @pytest.mark.parametrize("bus", ["wtp", "sbus"])
    async def test_select_patches_the_bus(self, bus):
        entity, c = self._make(bus=bus)
        await entity.async_select_option("off")
        patch = getattr(c.client, f"patch_{bus}_device")
        patch.assert_awaited_once_with(7, {"backlight_mode": "off"})
        assert entity.current_option == "off"
        entity.async_write_ha_state.assert_called_once()

    @pytest.mark.asyncio
    async def test_hub_answer_is_merged(self):
        entity, c = self._make()
        c.client.patch_wtp_device.return_value = {
            "backlight_mode": "auto",
            "backlight_brightness": 55,
        }
        await entity.async_select_option("auto")
        assert entity._device["backlight_brightness"] == 55

    @pytest.mark.asyncio
    async def test_patch_failure_raises(self):
        entity, c = self._make()
        c.client.patch_wtp_device.side_effect = RuntimeError("boom")
        with pytest.raises(HomeAssistantError, match="Cannot set backlight mode: boom"):
            await entity.async_select_option("off")
        assert entity.current_option == "fixed"

    @pytest.mark.asyncio
    async def test_unsupported_bus_raises(self, monkeypatch):
        entity, _ = self._make()
        monkeypatch.setattr("custom_components.sinum._backlight.bus_patch_method", lambda *_: None)
        with pytest.raises(HomeAssistantError, match="unsupported bus"):
            await entity.async_select_option("off")

    def test_unavailable_when_device_is_gone(self):
        entity, c = self._make()
        c.wtp_devices.clear()
        assert entity.available is False


class TestBrightness:
    def _make(self, **extra):
        c = _coordinator(wtp={7: _device(**extra)})
        return _wire(SinumBacklightBrightness(c, 7, "entry", "wtp")), c

    def test_identity(self):
        entity, _ = self._make()
        assert entity.unique_id == "entry_wtp_7_backlight_brightness"
        assert entity.translation_key == "backlight_brightness"
        assert entity.native_min_value == 0 and entity.native_max_value == 100
        assert entity.native_unit_of_measurement == "%"

    def test_native_value(self):
        entity, _ = self._make(backlight_brightness=40)
        assert entity.native_value == 40.0

    def test_native_value_unknown(self):
        entity, _ = self._make()
        entity._device.pop("backlight_brightness")
        assert entity.native_value is None

    @pytest.mark.asyncio
    async def test_set_in_fixed_mode(self):
        entity, c = self._make(backlight_mode="fixed")
        await entity.async_set_native_value(75.0)
        c.client.patch_wtp_device.assert_awaited_once_with(7, {"backlight_brightness": 75})
        assert entity.native_value == 75.0

    @pytest.mark.asyncio
    @pytest.mark.parametrize("mode", ["auto", "off", None])
    async def test_refused_outside_fixed_mode(self, mode):
        entity, c = self._make(backlight_mode=mode)
        with pytest.raises(HomeAssistantError, match="only be changed when .* fixed"):
            await entity.async_set_native_value(10.0)
        c.client.patch_wtp_device.assert_not_awaited()


class TestColourLights:
    def _make(self, key, **extra):
        c = _coordinator(wtp={7: _device(**extra)})
        return _wire(SinumButtonLight(c, 7, "entry", "wtp", key)), c

    @pytest.mark.parametrize(
        ("key", "unique_suffix", "translation"),
        [
            (WIDGET_COLOR_KEY, "backlight", "widget_color"),
            ("backlight_idle_color", "backlight_idle_color", "backlight_idle_color"),
            ("backlight_active_color", "backlight_active_color", "backlight_active_color"),
        ],
    )
    def test_identity(self, key, unique_suffix, translation):
        entity, _ = self._make(key)
        assert entity.unique_id == f"entry_wtp_7_{unique_suffix}"
        assert entity.translation_key == translation

    def test_widget_colour_keeps_its_old_unique_id(self):
        entity, _ = self._make(WIDGET_COLOR_KEY)
        assert entity.unique_id == "entry_wtp_7_backlight"

    def test_default_is_the_widget_colour(self):
        c = _coordinator(wtp={7: _device(color="#00ff00")})
        entity = _wire(SinumButtonLight(c, 7, "entry", "wtp"))
        assert entity.translation_key == "widget_color"
        assert entity.is_on is True

    def test_idle_and_active_read_their_own_property(self):
        idle, _ = self._make("backlight_idle_color", backlight_idle_color="#000000")
        active, _ = self._make("backlight_active_color")
        assert idle.is_on is False
        assert active.is_on is True
        assert active.hs_color[0] == pytest.approx(32.0, abs=1)

    @pytest.mark.asyncio
    async def test_turn_on_patches_only_its_own_key(self):
        entity, c = self._make("backlight_active_color")
        await entity.async_turn_on(**{ATTR_HS_COLOR: (0.0, 100.0)})
        c.client.patch_wtp_device.assert_awaited_once_with(7, {"backlight_active_color": "#FF0000"})
        assert entity._device["backlight_active_color"] == "#FF0000"
        assert entity._device["backlight_idle_color"] == "#112233"

    @pytest.mark.asyncio
    async def test_turn_off_writes_black_and_remembers_the_colour(self):
        entity, c = self._make("backlight_idle_color")
        await entity.async_turn_off()
        c.client.patch_wtp_device.assert_awaited_once_with(7, {"backlight_idle_color": "#000000"})
        assert entity.is_on is False
        c.client.patch_wtp_device.reset_mock()
        await entity.async_turn_on()
        c.client.patch_wtp_device.assert_awaited_once_with(7, {"backlight_idle_color": "#112233"})

    @pytest.mark.asyncio
    async def test_turn_on_from_black_without_memory_uses_the_default(self):
        entity, c = self._make("backlight_idle_color", backlight_idle_color="#000000")
        await entity.async_turn_on()
        c.client.patch_wtp_device.assert_awaited_once_with(7, {"backlight_idle_color": "#0072c3"})

    @pytest.mark.asyncio
    async def test_turn_off_twice_keeps_the_remembered_colour(self):
        entity, _ = self._make("backlight_idle_color")
        await entity.async_turn_off()
        await entity.async_turn_off()
        assert entity._last_color == "#112233"

    @pytest.mark.asyncio
    async def test_error_names_the_property(self):
        entity, c = self._make("backlight_idle_color")
        c.client.patch_wtp_device.side_effect = RuntimeError("422")
        with pytest.raises(HomeAssistantError, match="Cannot set backlight_idle_color"):
            await entity.async_turn_off()


class TestPlatformSetup:
    @staticmethod
    def _entry(c):
        entry = MagicMock()
        entry.runtime_data = c
        entry.entry_id = "entry"
        return entry

    @pytest.mark.asyncio
    async def test_select_platform_adds_a_mode_select_per_device(self):
        c = _coordinator(wtp={1: _device()}, sbus={2: _device(), 3: _device(labels=[])})
        added = []
        await select_platform.async_setup_entry(MagicMock(), self._entry(c), added.extend)
        modes = [e for e in added if isinstance(e, SinumBacklightModeSelect)]
        assert sorted(e.unique_id for e in modes) == [
            "entry_sbus_2_backlight_mode",
            "entry_wtp_1_backlight_mode",
        ]

    @pytest.mark.asyncio
    async def test_number_platform_adds_a_brightness_per_device(self):
        c = _coordinator(wtp={1: _device()}, sbus={2: _device()})
        added = []
        await number_platform.async_setup_entry(MagicMock(), self._entry(c), added.extend)
        brightness = [e for e in added if isinstance(e, SinumBacklightBrightness)]
        assert sorted(e.unique_id for e in brightness) == [
            "entry_sbus_2_backlight_brightness",
            "entry_wtp_1_backlight_brightness",
        ]

    @pytest.mark.asyncio
    async def test_light_platform_adds_two_backlight_colours_per_device(self):
        c = _coordinator(wtp={1: _device()})
        added = []
        await light_platform.async_setup_entry(MagicMock(), self._entry(c), added.extend)
        assert sorted(e.unique_id for e in added) == [
            "entry_wtp_1_backlight_active_color",
            "entry_wtp_1_backlight_idle_color",
        ]

    @pytest.mark.asyncio
    async def test_button_with_backlight_gets_widget_and_backlight_lights(self):
        button = _device(type="button", color="#0072c3")
        c = _coordinator(wtp={1: button})
        added = []
        await light_platform.async_setup_entry(MagicMock(), self._entry(c), added.extend)
        assert sorted(e.translation_key for e in added) == [
            "backlight_active_color",
            "backlight_idle_color",
            "widget_color",
        ]

    @pytest.mark.asyncio
    async def test_device_without_backlight_adds_nothing(self):
        c = _coordinator(wtp={1: _device(labels=[])})
        added = []
        await select_platform.async_setup_entry(MagicMock(), self._entry(c), added.extend)
        await number_platform.async_setup_entry(MagicMock(), self._entry(c), added.extend)
        await light_platform.async_setup_entry(MagicMock(), self._entry(c), added.extend)
        assert added == []


class TestTranslations:
    @pytest.mark.parametrize(
        "path", ["strings.json", "translations/en.json", "translations/pl.json"]
    )
    def test_every_translation_key_is_defined(self, path):
        entity = json.loads((_COMPONENT / path).read_text(encoding="utf-8"))["entity"]
        assert set(entity["light"]) == {
            "widget_color",
            "backlight_idle_color",
            "backlight_active_color",
        }
        assert set(entity["select"]["backlight_mode"]["state"]) == set(BACKLIGHT_MODES)
        assert entity["number"]["backlight_brightness"]["name"]

    def test_widget_colour_is_named_for_what_it_is(self):
        pl = json.loads((_COMPONENT / "translations/pl.json").read_text(encoding="utf-8"))
        en = json.loads((_COMPONENT / "translations/en.json").read_text(encoding="utf-8"))
        assert pl["entity"]["light"]["widget_color"]["name"] == "Kolor kafelka"
        assert en["entity"]["light"]["widget_color"]["name"] == "Widget colour"
