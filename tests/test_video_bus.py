"""Video bus: intercom parts, NVR channel detections (Sinum API 1.26).

The intercom payloads follow a lab board (firmware 1.26.0-alpha.9, addresses replaced). NVR
channels follow the OpenAPI 1.26.0 documentation (Device.Video.Nvr.Camera); no recorder is
available on the lab boards, so the NVR entities have not been checked against real hardware.
"""

from __future__ import annotations

import json as _json
from contextlib import asynccontextmanager
from unittest.mock import AsyncMock, MagicMock, patch

import aiohttp
import pytest
from homeassistant.components.binary_sensor import BinarySensorDeviceClass
from homeassistant.exceptions import HomeAssistantError

from custom_components.sinum._video_helpers import (
    INTERCOM_PART_TYPES,
    owner_id,
    video_command_method,
    video_device_info,
)
from custom_components.sinum.api import SinumClient
from custom_components.sinum.binary_sensor_video import build_video_binary_sensors
from custom_components.sinum.camera import SinumCamera, async_setup_entry
from custom_components.sinum.sensor_video import build_video_sensors
from custom_components.sinum.switch_video import (
    SinumIntercomRelaySwitch,
    SinumNvrDetectionSwitch,
    build_video_switches,
)

BASE = "http://10.0.1.1"


def _intercom_bus() -> dict[int, dict]:
    parts = {"ip": "10.0.2.20", "parent_id": 2, "status": "online", "labels": []}
    return {
        1: {"id": 1, "type": "onvif_camera", "name": "Garden", "parent_id": 1, "status": "online"},
        6: {"id": 6, "type": "intercom", "name": "Intercom", "parent_id": 2, "status": "online", "webrtc_offer": None},
        2: {"id": 2, "type": "relay", "name": "Relay", "state": False} | parts,
        3: {"id": 3, "type": "relay", "name": "Relay", "state": True} | parts,
        4: {"id": 4, "type": "two_state_input_sensor", "name": "Input", "state": True} | parts,
        7: {"id": 7, "type": "motion_sensor", "name": "Motion", "motion_detected": False, "time_since_motion": 22} | parts,
        8: {"id": 8, "type": "light_sensor", "name": "Light", "illuminance": 335} | parts,
    }


def _nvr_channel(**extra) -> dict:
    return {
        "id": 20,
        "type": "nvr_camera",
        "name": "Driveway",
        "status": "online",
        "parent_id": 9,
        "channel": 1,
        "supported_detections": ["motion", "human", "vehicle", "video_tamper", "alarm_in", "unknown_kind"],
        "detections_enabled": {"human": True, "motion": False},
        "motion_detected": True,
        "human_detected": False,
        "vehicle_detected": False,
        "tamper_detected": False,
        "alarm_input": True,
        "last_detection": {"type": "human", "time": "2026-12-09T10:00:00Z"},
        "time_since_detection": 42,
    } | extra


def _coordinator(*devices: dict, bus: dict | None = None) -> MagicMock:
    coordinator = MagicMock()
    coordinator.video_devices = bus if bus is not None else {d["id"]: d for d in devices}
    coordinator.client.patch_video_device = AsyncMock(return_value={"state": True})
    coordinator.client.command_device = AsyncMock(return_value={})
    return coordinator


def _wire(entity):
    entity.hass = MagicMock()
    entity.async_write_ha_state = MagicMock()
    return entity


def _by_key(entities, key):
    return next(e for e in entities if e.entity_description.key == key)


# ---------------------------------------------------------------------------- helpers


class TestGrouping:
    def test_intercom_parts_are_grouped_under_the_intercom(self):
        coordinator = _coordinator(bus=_intercom_bus())
        assert [owner_id(coordinator, i) for i in (2, 3, 4, 7, 8)] == [6, 6, 6, 6, 6]

    def test_cameras_and_nvr_channels_are_their_own_device(self):
        coordinator = _coordinator(bus=_intercom_bus() | {20: _nvr_channel()})
        assert (owner_id(coordinator, 1), owner_id(coordinator, 6), owner_id(coordinator, 20)) == (1, 6, 20)

    def test_a_part_without_an_intercom_stays_alone(self):
        bus = _intercom_bus()
        del bus[6]
        assert owner_id(_coordinator(bus=bus), 2) == 2

    def test_device_info_matches_the_camera_entity_so_registry_entries_merge(self):
        coordinator = _coordinator(bus=_intercom_bus())
        info = video_device_info(coordinator, 2, "e")
        assert info["identifiers"] == {("sinum", "e_video_6")}
        assert (info["name"], info["manufacturer"], info["model"]) == ("Intercom", "Sinum", "intercom")

    def test_device_info_defaults(self):
        info = video_device_info(_coordinator({"id": 3}), 3, "e")
        assert info["name"] == "Sinum Camera 3"
        assert info["model"] == "ip_camera"

    async def test_command_method_is_bound_to_the_video_bus(self):
        coordinator = _coordinator()
        await video_command_method(coordinator)(20, "enable_detection", {"enable_detection": "human"})
        coordinator.client.command_device.assert_awaited_once_with(
            "video", 20, "enable_detection", {"enable_detection": "human"}
        )


class TestCameraPlatform:
    async def test_only_cameras_get_a_camera_entity(self):
        """Intercom relays and sensors used to show up as cameras."""
        coordinator = _coordinator(bus=_intercom_bus() | {20: _nvr_channel()})
        entry = MagicMock(runtime_data=coordinator, entry_id="e")
        added: list = []
        with patch("custom_components.sinum.camera.async_register_webrtc_provider"):
            await async_setup_entry(MagicMock(), entry, added.extend)
        assert sorted(c._device_id for c in added) == [1, 6, 20]
        assert all(isinstance(c, SinumCamera) for c in added)

    def test_intercom_part_types_are_the_four_non_camera_types(self):
        assert INTERCOM_PART_TYPES == {"relay", "two_state_input_sensor", "motion_sensor", "light_sensor"}


# ---------------------------------------------------------------------------- binary sensors


class TestBinarySensors:
    def _sensors(self, bus):
        return {
            (s._device_id, s.entity_description.key): _wire(s)
            for s in build_video_binary_sensors(_coordinator(bus=bus), "e")
        }

    def test_intercom_parts(self):
        sensors = self._sensors(_intercom_bus())
        assert sensors[(4, "input")].is_on is True
        assert sensors[(7, "motion")].is_on is False
        assert sensors[(7, "motion")].entity_description.device_class is BinarySensorDeviceClass.MOTION

    def test_a_call_is_on_while_the_intercom_has_a_webrtc_offer(self):
        bus = _intercom_bus()
        assert self._sensors(bus)[(6, "call")].is_on is False
        bus[6]["webrtc_offer"] = {"sdp": "v=0", "session_id": "s1", "to": ""}
        assert self._sensors(bus)[(6, "call")].is_on is True

    def test_cameras_and_other_parts_get_no_binary_sensor(self):
        bus = _intercom_bus()
        ids = {device_id for device_id, _ in self._sensors(bus)}
        assert ids == {4, 6, 7}

    def test_nvr_channel_gets_one_sensor_per_supported_detection(self):
        sensors = self._sensors({20: _nvr_channel()})
        assert {key for _, key in sensors} == {
            "detection_motion",
            "detection_human",
            "detection_vehicle",
            "detection_video_tamper",
            "detection_alarm_in",
        }  # "unknown_kind" is ignored

    def test_nvr_values_use_the_documented_fields(self):
        sensors = self._sensors({20: _nvr_channel()})
        assert sensors[(20, "detection_motion")].is_on is True
        assert sensors[(20, "detection_human")].is_on is False
        assert sensors[(20, "detection_video_tamper")].is_on is False  # field tamper_detected
        assert sensors[(20, "detection_alarm_in")].is_on is True  # field alarm_input

    def test_names_come_from_the_device_class_or_a_translation_key(self):
        sensors = self._sensors({20: _nvr_channel()})
        assert sensors[(20, "detection_motion")].entity_description.translation_key is None
        assert sensors[(20, "detection_vehicle")].entity_description.translation_key == "nvr_detection_vehicle"
        assert sensors[(20, "detection_video_tamper")].entity_description.device_class is BinarySensorDeviceClass.TAMPER

    def test_a_detection_the_channel_does_not_report_is_unknown(self):
        channel = _nvr_channel()
        del channel["vehicle_detected"]
        assert self._sensors({20: channel})[(20, "detection_vehicle")].is_on is None

    def test_channel_without_supported_detections(self):
        assert self._sensors({20: _nvr_channel(supported_detections=None)}) == {}

    def test_unique_id_and_device_group(self):
        sensor = self._sensors(_intercom_bus())[(7, "motion")]
        assert sensor.unique_id == "e_video_7_motion"
        assert sensor._attr_device_info["identifiers"] == {("sinum", "e_video_6")}

    def test_unavailable_when_the_device_disappears(self):
        sensor = self._sensors(_intercom_bus())[(4, "input")]
        sensor.coordinator.video_devices.clear()
        assert sensor.available is False


# ---------------------------------------------------------------------------- sensors


class TestSensors:
    def _sensors(self, bus):
        return {
            (s._device_id, s.entity_description.key): _wire(s)
            for s in build_video_sensors(_coordinator(bus=bus), "e")
        }

    def test_illuminance_of_the_intercom_light_sensor(self):
        sensor = self._sensors(_intercom_bus())[(8, "illuminance")]
        assert sensor.native_value == 335
        assert sensor.native_unit_of_measurement == "lx"

    def test_only_light_sensors_and_nvr_channels_get_sensors(self):
        assert {d for d, _ in self._sensors(_intercom_bus())} == {8}
        assert {k for _, k in self._sensors({20: _nvr_channel()})} == {"last_detection"}

    def test_last_detection_type_and_age(self):
        sensor = self._sensors({20: _nvr_channel()})[(20, "last_detection")]
        assert sensor.native_value == "human"
        assert sensor.extra_state_attributes == {"seconds_since_detection": 42}

    @pytest.mark.parametrize(
        "extra",
        [{"last_detection": None}, {"last_detection": {"type": "brand_new"}}],
    )
    def test_nothing_detected_or_an_unknown_kind_is_unknown(self, extra):
        sensor = self._sensors({20: _nvr_channel(**extra)})[(20, "last_detection")]
        assert sensor.native_value is None

    @pytest.mark.parametrize("seconds", [None, -1])
    def test_no_age_when_nothing_was_detected_yet(self, seconds):
        sensor = self._sensors({20: _nvr_channel(time_since_detection=seconds)})[(20, "last_detection")]
        assert sensor.extra_state_attributes == {}

    def test_no_attributes_on_other_sensors(self):
        assert self._sensors(_intercom_bus())[(8, "illuminance")].extra_state_attributes == {}


# ---------------------------------------------------------------------------- switches


class TestIntercomRelay:
    def _switch(self, state=False):
        bus = _intercom_bus()
        bus[2]["state"] = state
        coordinator = _coordinator(bus=bus)
        return _wire(SinumIntercomRelaySwitch(coordinator, 2, "e")), coordinator

    @pytest.mark.parametrize(("state", "expected"), [(True, True), (False, False)])
    def test_is_on(self, state, expected):
        assert self._switch(state)[0].is_on is expected

    def test_state_unknown_when_missing(self):
        switch, coordinator = self._switch()
        del coordinator.video_devices[2]["state"]
        assert switch.is_on is None

    def test_name_and_grouping(self):
        switch, _ = self._switch()
        assert switch.name == "Relay"
        assert switch.unique_id == "e_video_2_relay"
        assert switch._attr_device_info["identifiers"] == {("sinum", "e_video_6")}

    async def test_turn_on_patches_state_and_stores_the_answer(self):
        switch, coordinator = self._switch()
        await switch.async_turn_on()
        coordinator.client.patch_video_device.assert_awaited_once_with(2, {"state": True})
        assert coordinator.video_devices[2]["state"] is True

    async def test_turn_off(self):
        switch, coordinator = self._switch(state=True)
        coordinator.client.patch_video_device.return_value = {"state": False}
        await switch.async_turn_off()
        coordinator.client.patch_video_device.assert_awaited_once_with(2, {"state": False})
        assert switch.is_on is False

    @pytest.mark.parametrize("method", ["async_turn_on", "async_turn_off"])
    async def test_hub_error_is_a_homeassistant_error(self, method):
        switch, coordinator = self._switch()
        coordinator.client.patch_video_device.side_effect = Exception("gateway timeout")
        with pytest.raises(HomeAssistantError, match="gateway timeout"):
            await getattr(switch, method)()

    async def test_device_removed_while_switching_does_not_crash(self):
        switch, coordinator = self._switch()
        coordinator.video_devices.clear()
        await switch.async_turn_on()
        switch.async_write_ha_state.assert_called_once()


class TestNvrDetectionSwitch:
    def _switch(self, detection="human", **extra):
        coordinator = _coordinator(_nvr_channel(**extra))
        return _wire(SinumNvrDetectionSwitch(coordinator, 20, "e", detection)), coordinator

    @pytest.mark.parametrize(
        ("detection", "expected"), [("human", True), ("motion", False), ("face", None)]
    )
    def test_is_on_reads_detections_enabled(self, detection, expected):
        assert self._switch(detection)[0].is_on is expected

    def test_name_placeholder_and_ids(self):
        switch, _ = self._switch("line_crossing", detections_enabled={"line_crossing": True})
        assert switch._attr_translation_placeholders == {"detection": "line crossing"}
        assert switch.unique_id == "e_video_20_detection_line_crossing_enabled"

    async def test_turn_on_sends_enable_detection(self):
        switch, coordinator = self._switch("motion")
        await switch.async_turn_on()
        coordinator.client.command_device.assert_awaited_once_with(
            "video", 20, "enable_detection", {"enable_detection": "motion"}
        )

    async def test_turn_off_sends_disable_detection(self):
        switch, coordinator = self._switch("human")
        await switch.async_turn_off()
        coordinator.client.command_device.assert_awaited_once_with(
            "video", 20, "disable_detection", {"disable_detection": "human"}
        )

    async def test_state_is_not_guessed_the_recorder_applies_it_later(self):
        switch, _ = self._switch("motion")
        await switch.async_turn_on()
        assert switch.is_on is False  # still the recorder's last reported value

    async def test_hub_error_is_a_homeassistant_error(self):
        switch, coordinator = self._switch()
        coordinator.client.command_device.side_effect = Exception("recorder offline")
        with pytest.raises(HomeAssistantError, match="Cannot enable detection: recorder offline"):
            await switch.async_turn_on()


class TestBuildSwitches:
    def test_relays_and_nvr_detections_only(self):
        coordinator = _coordinator(bus=_intercom_bus() | {20: _nvr_channel()})
        switches = build_video_switches(coordinator, "e")
        kinds = [type(s) for s in switches]
        assert kinds.count(SinumIntercomRelaySwitch) == 2
        assert kinds.count(SinumNvrDetectionSwitch) == 2  # detections_enabled has two keys

    def test_nvr_without_detection_switches(self):
        coordinator = _coordinator(_nvr_channel(detections_enabled=None))
        assert build_video_switches(coordinator, "e") == []


# ---------------------------------------------------------------------------- client


@asynccontextmanager
async def _fake_timeout(*args, **kwargs):
    yield


class TestClient:
    async def test_patch_video_device(self):
        resp = MagicMock()
        resp.status = 200
        resp.read = AsyncMock(return_value=_json.dumps({"data": {"id": 2, "state": True}}).encode())
        session = MagicMock(spec=aiohttp.ClientSession)
        session.request = AsyncMock(return_value=resp)
        client = SinumClient("10.0.1.1", session, api_token="tok")
        with patch("custom_components.sinum.api.asyncio.timeout", _fake_timeout):
            result = await client.patch_video_device(2, {"state": True})
        call = session.request.await_args
        assert call.args[:2] == ("PATCH", f"{BASE}/api/v1/devices/video/2")
        assert call.kwargs["json"] == {"state": True}
        assert result["state"] is True
