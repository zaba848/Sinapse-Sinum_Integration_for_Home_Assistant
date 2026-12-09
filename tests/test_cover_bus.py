"""Tests for the shared bus blind cover (WTP/SBUS) — Lua API manual v1.26.0 semantics.

Covers: configuration_completed gate, percent_opening_control label snapping,
WTP tilt support and state restore.
"""

from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from homeassistant.components.cover import CoverEntityFeature
from homeassistant.exceptions import HomeAssistantError

from custom_components.sinum._cover_helpers import (
    _allowed_opening,
    _blind_features,
    _ensure_blind_configured,
)
from custom_components.sinum.cover import SinumSbusBlindCover, SinumWtpBlindCover


def _device(**extra):
    return {
        "id": 7,
        "type": "blind_controller",
        "current_opening": 40,
        "target_opening": 40,
    } | extra


def _make(cls, store_attr, device):
    coord = MagicMock()
    coord.wtp_devices = {}
    coord.sbus_devices = {}
    setattr(coord, store_attr, {7: device} if device is not None else {})
    coord.client.command_device = AsyncMock(return_value={})
    with patch("homeassistant.helpers.frame.report_usage", return_value=None):
        entity = cls(coord, 7, "e")
    entity.hass = MagicMock()
    entity.async_write_ha_state = MagicMock()
    return entity


def _wtp(**extra):
    return _make(SinumWtpBlindCover, "wtp_devices", _device(**extra))


def _sbus(**extra):
    return _make(SinumSbusBlindCover, "sbus_devices", _device(**extra))


class TestAllowedOpening:
    @pytest.mark.parametrize("pos", [0, 37, 100])
    def test_unchanged_when_hub_reports_no_labels(self, pos):
        assert _allowed_opening({}, pos) == pos

    def test_unchanged_with_percent_opening_control_label(self):
        assert _allowed_opening({"labels": ["percent_opening_control"]}, 37) == 37

    @pytest.mark.parametrize(
        ("pos", "expected"), [(0, 0), (24, 0), (25, 50), (50, 50), (74, 50), (75, 100), (100, 100)]
    )
    def test_snaps_to_coarse_steps_without_label(self, pos, expected):
        assert _allowed_opening({"labels": ["has_backlight"]}, pos) == expected


class TestEnsureConfigured:
    @pytest.mark.parametrize("device", [{}, {"configuration_completed": True}])
    def test_passes_when_configured_or_unknown(self, device):
        _ensure_blind_configured(device, "x")

    def test_raises_when_not_calibrated(self):
        with pytest.raises(HomeAssistantError, match="not calibrated"):
            _ensure_blind_configured({"configuration_completed": False}, "Salon")


class TestBlindFeatures:
    def test_tilt_only_when_reported(self):
        assert not _blind_features({}) & CoverEntityFeature.SET_TILT_POSITION
        assert _blind_features({"current_tilt": 0}) & CoverEntityFeature.SET_TILT_POSITION
        assert _blind_features({"target_tilt": 0}) & CoverEntityFeature.SET_TILT_POSITION


class TestWtpTilt:
    def test_wtp_exposes_tilt_when_reported(self):
        entity = _wtp(current_tilt=30, target_tilt=30)
        assert entity.supported_features & CoverEntityFeature.SET_TILT_POSITION
        assert entity.current_cover_tilt_position == 30

    def test_wtp_without_tilt(self):
        entity = _wtp()
        assert not entity.supported_features & CoverEntityFeature.SET_TILT_POSITION
        assert entity.current_cover_tilt_position is None

    async def test_wtp_set_tilt_sends_tilt_command(self):
        entity = _wtp(current_tilt=30)
        await entity.async_set_cover_tilt_position(tilt_position=60)
        entity.coordinator.client.command_device.assert_awaited_once_with("wtp", 7, "tilt", {'tilt': 60})


class TestNotCalibrated:
    @pytest.mark.parametrize(
        ("method", "kwargs"),
        [
            ("async_open_cover", {}),
            ("async_close_cover", {}),
            ("async_set_cover_position", {"position": 30}),
            ("async_set_cover_tilt_position", {"tilt_position": 30}),
        ],
    )
    async def test_movement_blocked_with_clear_error(self, method, kwargs):
        entity = _wtp(configuration_completed=False)
        with pytest.raises(HomeAssistantError, match="not calibrated"):
            await getattr(entity, method)(**kwargs)
        entity.coordinator.client.command_device.assert_not_awaited()

    async def test_stop_still_allowed(self):
        entity = _wtp(configuration_completed=False)
        await entity.async_stop_cover()
        entity.coordinator.client.command_device.assert_awaited_once_with("wtp", 7, "stop", None)


class TestCoarsePositionOnBus:
    async def test_sbus_set_position_snapped_without_label(self):
        entity = _sbus(labels=[])
        await entity.async_set_cover_position(position=37)
        entity.coordinator.client.command_device.assert_awaited_once_with("sbus", 7, "open", {'open': 50})

    async def test_wtp_set_position_exact_with_label(self):
        entity = _wtp(labels=["percent_opening_control"])
        await entity.async_set_cover_position(position=37)
        entity.coordinator.client.command_device.assert_awaited_once_with("wtp", 7, "open", {'open': 37})


class TestUnsupportedBus:
    async def test_unknown_bus_raises_instead_of_patching(self):
        entity = _wtp()
        entity._bus = "unknown_bus"
        assert entity.available is False  # no store for the bus → no device
        with pytest.raises(HomeAssistantError, match="Unsupported bus"):
            await entity.async_stop_cover()


class TestRestore:
    async def test_wtp_restores_position_and_tilt_when_device_missing(self):
        entity = _make(SinumWtpBlindCover, "wtp_devices", None)
        last = MagicMock(
            state="open", attributes={"current_position": 55, "current_tilt_position": 20}
        )
        entity.async_get_last_state = AsyncMock(return_value=last)
        with patch(
            "homeassistant.helpers.update_coordinator.CoordinatorEntity.async_added_to_hass",
            new=AsyncMock(),
        ):
            await entity.async_added_to_hass()
        assert entity.current_cover_position == 55
        assert entity.current_cover_tilt_position == 20
        assert entity.available is False


class TestDocumentedCommands:
    """Blind commands follow Sinum API 1.26.0: up / down / stop / open{open} / tilt{tilt}.

    The hub ignores the pre-1.26 ``PATCH {"command": ...}`` body (HTTP 304, verified on a
    WTP and an SBUS blind controller), so these exact calls are the contract.
    """

    @pytest.mark.parametrize(
        ("make", "bus"), [(_wtp, "wtp"), (_sbus, "sbus")], ids=["wtp", "sbus"]
    )
    async def test_open_close_stop_use_up_down_stop(self, make, bus):
        entity = make()
        send = entity.coordinator.client.command_device
        await entity.async_open_cover()
        await entity.async_close_cover()
        await entity.async_stop_cover()
        assert [c.args for c in send.await_args_list] == [
            (bus, 7, "up", None),
            (bus, 7, "down", None),
            (bus, 7, "stop", None),
        ]

    async def test_position_and_tilt_use_documented_parameter_names(self):
        entity = _wtp(labels=["percent_opening_control", "percent_tilt_control"])
        send = entity.coordinator.client.command_device
        await entity.async_set_cover_position(position=37)
        await entity.async_set_cover_tilt_position(tilt_position=80)
        assert [c.args for c in send.await_args_list] == [
            ("wtp", 7, "open", {"open": 37}),
            ("wtp", 7, "tilt", {"tilt": 80}),
        ]

    async def test_hub_answer_replaces_the_cached_device(self):
        entity = _wtp()
        entity.coordinator.client.command_device.return_value = {"target_opening": 90}
        await entity.async_set_cover_position(position=90)
        assert entity.coordinator.wtp_devices[7]["target_opening"] == 90
        assert entity.is_opening is True  # target 90 > current 40 as soon as the hub answers
        entity.async_write_ha_state.assert_called_once()

    async def test_hub_failure_is_a_homeassistant_error_with_the_reason(self):
        entity = _sbus()
        entity.coordinator.client.command_device.side_effect = Exception("Hub did not apply")
        with pytest.raises(HomeAssistantError, match="Cannot open cover: Hub did not apply"):
            await entity.async_open_cover()
        entity.async_write_ha_state.assert_not_called()

    async def test_device_removed_while_commanding_does_not_crash(self):
        entity = _wtp()
        entity.coordinator.wtp_devices.clear()
        await entity.async_stop_cover()
        entity.async_write_ha_state.assert_called_once()


class TestTiltFeatureDetection:
    @pytest.mark.parametrize(
        "device",
        [{"labels": ["percent_tilt_control"]}, {"current_tilt": None}, {"last_set_target_tilt": 20}],
    )
    def test_tilt_offered(self, device):
        assert _blind_features(device) & CoverEntityFeature.SET_TILT_POSITION

    @pytest.mark.parametrize(
        "device", [{}, {"labels": ["percent_opening_control"]}, {"last_set_target_tilt": None}]
    )
    def test_tilt_not_offered(self, device):
        assert not _blind_features(device) & CoverEntityFeature.SET_TILT_POSITION


class TestVirtualIntegratorCommands:
    def _integrator(self, **extra):
        from custom_components.sinum.cover import SinumBlindCover

        coord = MagicMock()
        coord.virtual_devices = {
            9: {"id": 9, "type": "blind_controller_integrator", "last_set_target_opening": 0} | extra
        }
        coord.client.command_device = AsyncMock(return_value={"last_set_target_opening": 60})
        with patch("homeassistant.helpers.frame.report_usage", return_value=None):
            entity = SinumBlindCover(coord, 9, "e")
        entity.hass = MagicMock()
        entity.async_write_ha_state = MagicMock()
        return entity

    async def test_commands(self):
        entity = self._integrator(labels=["percent_opening_control", "percent_tilt_control"])
        send = entity.coordinator.client.command_device
        await entity.async_open_cover()
        await entity.async_close_cover()
        await entity.async_set_cover_position(position=60)
        await entity.async_set_cover_tilt_position(tilt_position=10)
        await entity.async_stop_cover()
        assert [c.args for c in send.await_args_list] == [
            ("virtual", 9, "up", None),
            ("virtual", 9, "down", None),
            ("virtual", 9, "open", {"open": 60}),
            ("virtual", 9, "tilt", {"tilt": 10}),
            ("virtual", 9, "stop", None),
        ]
        assert entity.current_cover_position == 60

    def test_tilt_only_when_the_integrator_has_the_label(self):
        no_tilt = self._integrator(labels=["percent_opening_control"])
        assert not no_tilt.supported_features & CoverEntityFeature.SET_TILT_POSITION
        with_tilt = self._integrator(labels=["percent_tilt_control"])
        assert with_tilt.supported_features & CoverEntityFeature.SET_TILT_POSITION

    async def test_position_snapped_when_integrator_lacks_percent_control(self):
        entity = self._integrator(labels=["has_backlight"])
        await entity.async_set_cover_position(position=30)
        entity.coordinator.client.command_device.assert_awaited_once_with(
            "virtual", 9, "open", {"open": 50}
        )


class TestMovementDetection:
    """is_opening / is_closing without a motion flag (firmware 1.26 sends none)."""

    @pytest.mark.parametrize("make", [_wtp, _sbus], ids=["wtp", "sbus"])
    def test_delta_means_movement(self, make):
        assert make(current_opening=20, target_opening=80).is_opening is True
        assert make(current_opening=80, target_opening=20).is_closing is True

    @pytest.mark.parametrize("make", [_wtp, _sbus], ids=["wtp", "sbus"])
    def test_at_rest(self, make):
        entity = make(current_opening=40, target_opening=40)
        assert entity.is_opening is False
        assert entity.is_closing is False

    def test_explicit_idle_flag_from_the_hub_wins(self):
        entity = _wtp(current_opening=20, target_opening=80, action_in_progress=False)
        assert entity.is_opening is False

    def test_missing_values_are_not_movement(self):
        entity = _wtp(current_opening=None)
        assert entity.is_opening is False
        assert entity.is_closing is False
