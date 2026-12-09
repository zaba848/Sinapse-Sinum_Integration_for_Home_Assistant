"""Documented device commands: POST /devices/<bus>/<id>/command/<command> (Sinum API 1.26.0).

Hardware check, 2026-12-09, firmware 1.26.0-alpha.7 and alpha.9: a blind controller answers the legacy
``PATCH {"command": "open", "opening_percentage": N}`` with HTTP 304 and does nothing, while
``POST .../command/open`` (body ``{"open": N}``) returns 200 with the updated device and moves it.
The old client sent the legacy body and treated 304 as success, so blind commands failed
silently. On the documented endpoint 304 is a legitimate "nothing to do" (``stop`` on an idle
blind), so it is accepted there.
"""

from __future__ import annotations

import json as _json
from contextlib import asynccontextmanager
from unittest.mock import AsyncMock, MagicMock, patch

import aiohttp
import pytest

from custom_components.sinum._api_helpers import _legacy_command_payload
from custom_components.sinum._bus_registry import bus_command_method
from custom_components.sinum.api import SinumClient, SinumNotSupportedError

BASE = "http://10.0.1.1"


@asynccontextmanager
async def _fake_timeout(*args, **kwargs):
    yield


def _response(status: int, data: object = None) -> MagicMock:
    resp = MagicMock()
    resp.status = status
    resp.read = AsyncMock(return_value=_json.dumps(data if data is not None else {}).encode())
    return resp


def _client(*responses: MagicMock) -> tuple[SinumClient, MagicMock]:
    session = MagicMock(spec=aiohttp.ClientSession)
    session.request = AsyncMock(side_effect=list(responses))
    return SinumClient("10.0.1.1", session, api_token="tok"), session


class TestCommandDevice:
    async def test_posts_to_the_documented_endpoint(self):
        client, session = _client(_response(200, {"data": {"id": 7, "target_opening": 40}}))
        with patch("custom_components.sinum.api.asyncio.timeout", _fake_timeout):
            result = await client.command_device("wtp", 7, "open", {"open": 40})
        call = session.request.await_args
        assert call.args[0] == "POST"
        assert call.args[1] == f"{BASE}/api/v1/devices/wtp/7/command/open"
        assert call.kwargs["json"] == {"open": 40}
        assert result == {"id": 7, "target_opening": 40}

    async def test_commands_without_parameters_send_an_empty_object(self):
        client, session = _client(_response(200, {"data": {"id": 3}}))
        with patch("custom_components.sinum.api.asyncio.timeout", _fake_timeout):
            await client.command_device("sbus", 3, "stop")
        assert session.request.await_args.kwargs["json"] == {}
        assert session.request.await_args.args[1].endswith("/api/v1/devices/sbus/3/command/stop")

    async def test_nothing_to_do_is_accepted(self):
        """stop on an idle blind: the hub answers 304 (hardware, fw 1.26.0-alpha.7)."""
        client, session = _client(_response(304))
        with patch("custom_components.sinum.api.asyncio.timeout", _fake_timeout):
            result = await client.command_device("sbus", 3, "stop")
        assert result == {}
        assert session.request.await_count == 1  # no fallback to the legacy PATCH

    async def test_falls_back_to_the_legacy_patch_when_the_endpoint_is_missing(self):
        client, session = _client(_response(404), _response(200, {"data": {"id": 7}}))
        with patch("custom_components.sinum.api.asyncio.timeout", _fake_timeout):
            result = await client.command_device("wtp", 7, "open", {"open": 40})
        legacy = session.request.await_args_list[1]
        assert legacy.args[0] == "PATCH"
        assert legacy.args[1] == f"{BASE}/api/v1/devices/wtp/7"
        assert legacy.kwargs["json"] == {"command": "open", "opening_percentage": 40}
        assert result == {"id": 7}

    async def test_legacy_patch_answer_is_passed_through(self):
        """Old firmware: the gate answered the legacy PATCH with 304 (async relay pulse)."""
        client, _ = _client(_response(404), _response(304))
        with patch("custom_components.sinum.api.asyncio.timeout", _fake_timeout):
            assert await client.command_device("virtual", 9, "full_open") == {}

    async def test_missing_endpoint_for_a_command_without_legacy_form_is_raised(self):
        client, session = _client(_response(404))
        with (
            patch("custom_components.sinum.api.asyncio.timeout", _fake_timeout),
            pytest.raises(SinumNotSupportedError, match="not found"),
        ):
            await client.command_device("wtp", 7, "calibration", {"calibration": "start_automatic"})
        assert session.request.await_count == 1


class TestLegacyCommandPayload:
    @pytest.mark.parametrize(
        ("command", "body", "expected"),
        [
            ("up", None, {"command": "open", "opening_percentage": 100}),
            ("down", None, {"command": "open", "opening_percentage": 0}),
            ("open", {"open": 37}, {"command": "open", "opening_percentage": 37}),
            ("tilt", {"tilt": 20}, {"command": "tilt", "tilt_percentage": 20}),
            ("stop", None, {"command": "stop"}),
            ("full_open", None, {"command": "full_open"}),
            ("close", None, {"command": "close"}),
            ("lock", None, {"command": "lock"}),
            ("unlock", None, {"command": "unlock"}),
        ],
    )
    def test_translation(self, command, body, expected):
        assert _legacy_command_payload(command, body) == expected

    @pytest.mark.parametrize(
        ("command", "body"),
        [("calibration", None), ("open", None), ("open", {}), ("tilt", None), ("enqueue_action", {})],
    )
    def test_no_legacy_form(self, command, body):
        assert _legacy_command_payload(command, body) is None


class TestBusCommandMethod:
    @pytest.mark.parametrize("bus", ["virtual", "wtp", "sbus", "slink", "lora", "ocpp", "video"])
    async def test_binds_the_bus_name(self, bus):
        coordinator = MagicMock()
        coordinator.client.command_device = AsyncMock(return_value={"id": 1})
        send = bus_command_method(coordinator, bus)
        assert await send(1, "stop", None) == {"id": 1}
        coordinator.client.command_device.assert_awaited_once_with(bus, 1, "stop", None)

    async def test_regulator_alias_uses_the_parent_bus(self):
        coordinator = MagicMock()
        coordinator.client.command_device = AsyncMock(return_value={})
        send = bus_command_method(coordinator, "wtp_regulator")
        await send(4, "open", {"open": 10})
        coordinator.client.command_device.assert_awaited_once_with("wtp", 4, "open", {"open": 10})

    @pytest.mark.parametrize("bus", ["modbus", "no_such_bus"])
    def test_buses_without_commands(self, bus):
        assert bus_command_method(MagicMock(), bus) is None
