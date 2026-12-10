"""ensure_bridge: create, update or leave the bridge on the hub, and never break setup."""

from __future__ import annotations

import logging
from unittest.mock import AsyncMock, MagicMock

import pytest

from custom_components.sinum.api import (
    SinumAuthError,
    SinumConnectionError,
    SinumNotSupportedError,
)
from custom_components.sinum.bridge import ensure_bridge
from custom_components.sinum.const import BRIDGE_UID, BRIDGE_VERSION


def _coordinator(devices=None):
    c = MagicMock()
    c.virtual_devices = dict(devices or {})
    c.bridge_device_id = None
    c.client.create_virtual_device = AsyncMock(
        return_value={
            "id": 93,
            "integration_uid": BRIDGE_UID,
            "integration_version": BRIDGE_VERSION,
        }
    )
    c.client.patch_virtual_device = AsyncMock(return_value={})
    return c


def _installed(version=BRIDGE_VERSION, **extra):
    return {"id": 12, "integration_uid": BRIDGE_UID, "integration_version": version, **extra}


class TestMissingBridge:
    @pytest.mark.asyncio
    async def test_creates_it_and_puts_it_into_the_store(self):
        coordinator = _coordinator()
        assert await ensure_bridge(coordinator, True) == 93
        sent = coordinator.client.create_virtual_device.await_args.args[0]
        assert sent["integration_uid"] == BRIDGE_UID
        assert coordinator.virtual_devices[93]["integration_uid"] == BRIDGE_UID
        assert coordinator.bridge_device_id == 93

    @pytest.mark.asyncio
    async def test_a_reply_without_an_id_is_a_failure_not_a_crash(self, caplog):
        coordinator = _coordinator()
        coordinator.client.create_virtual_device = AsyncMock(return_value={})
        with caplog.at_level(logging.WARNING):
            assert await ensure_bridge(coordinator, True) is None
        assert coordinator.bridge_device_id is None
        assert "no id" in caplog.text


class TestInstalledBridge:
    @pytest.mark.asyncio
    async def test_current_version_is_left_alone(self):
        coordinator = _coordinator({12: _installed()})
        assert await ensure_bridge(coordinator, True) == 12
        coordinator.client.create_virtual_device.assert_not_awaited()
        coordinator.client.patch_virtual_device.assert_not_awaited()
        assert coordinator.bridge_device_id == 12

    @pytest.mark.asyncio
    async def test_newer_version_is_not_downgraded(self):
        coordinator = _coordinator({12: _installed("99.0.0")})
        assert await ensure_bridge(coordinator, True) == 12
        coordinator.client.patch_virtual_device.assert_not_awaited()

    @pytest.mark.asyncio
    async def test_older_version_is_updated_in_place(self):
        old = _installed("0.1.0", elements=[{"name": "status", "uuid": "u", "value": "x"}])
        coordinator = _coordinator({12: old})
        assert await ensure_bridge(coordinator, True) == 12
        device_id, payload = coordinator.client.patch_virtual_device.await_args.args
        assert device_id == 12
        assert payload["integration_version"] == BRIDGE_VERSION
        assert payload["elements"][0]["uuid"] == "u"
        coordinator.client.create_virtual_device.assert_not_awaited()
        assert coordinator.virtual_devices[12]["integration_version"] == BRIDGE_VERSION

    @pytest.mark.asyncio
    async def test_failed_update_keeps_the_old_bridge_usable(self, caplog):
        coordinator = _coordinator({12: _installed("0.1.0")})
        coordinator.client.patch_virtual_device = AsyncMock(side_effect=SinumConnectionError("422"))
        with caplog.at_level(logging.WARNING):
            assert await ensure_bridge(coordinator, True) == 12
        assert "Could not update" in caplog.text


class TestDisabledAndFailing:
    @pytest.mark.asyncio
    async def test_disabled_option_touches_nothing(self):
        coordinator = _coordinator()
        assert await ensure_bridge(coordinator, False) is None
        coordinator.client.create_virtual_device.assert_not_awaited()

    @pytest.mark.asyncio
    @pytest.mark.parametrize(
        "error", [SinumNotSupportedError("404"), SinumConnectionError("403"), SinumAuthError("401")]
    )
    async def test_hub_errors_give_one_warning_and_no_bridge(self, error, caplog):
        coordinator = _coordinator()
        coordinator.client.create_virtual_device = AsyncMock(side_effect=error)
        with caplog.at_level(logging.WARNING):
            assert await ensure_bridge(coordinator, True) is None
        assert coordinator.bridge_device_id is None
        warnings = [r for r in caplog.records if r.levelno == logging.WARNING]
        assert len(warnings) == 1
        assert "bridge" in warnings[0].getMessage()
