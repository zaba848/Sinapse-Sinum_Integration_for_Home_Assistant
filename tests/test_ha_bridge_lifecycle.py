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
    c.client.delete_virtual_device = AsyncMock(return_value=None)
    c.client.get_virtual_devices = AsyncMock(return_value=[])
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


class TestStoreIsNotTheHubsWord:
    """The coordinator keeps its old (empty) store when the device list fails; that is not "absent"."""

    @pytest.mark.asyncio
    async def test_a_failed_listing_creates_nothing(self, caplog):
        coordinator = _coordinator()
        coordinator.client.get_virtual_devices = AsyncMock(side_effect=SinumConnectionError("408"))
        with caplog.at_level(logging.WARNING):
            assert await ensure_bridge(coordinator, True) is None
        coordinator.client.create_virtual_device.assert_not_awaited()
        assert coordinator.bridge_device_id is None
        assert "Could not check" in caplog.text

    @pytest.mark.asyncio
    async def test_a_bridge_the_store_missed_is_adopted_not_duplicated(self):
        coordinator = _coordinator()
        coordinator.client.get_virtual_devices = AsyncMock(return_value=[_installed()])
        assert await ensure_bridge(coordinator, True) == 12
        coordinator.client.create_virtual_device.assert_not_awaited()
        assert coordinator.virtual_devices[12]["integration_uid"] == BRIDGE_UID

    @pytest.mark.asyncio
    async def test_an_adopted_old_bridge_is_still_updated(self):
        coordinator = _coordinator()
        coordinator.client.get_virtual_devices = AsyncMock(return_value=[_installed("0.1.0")])
        assert await ensure_bridge(coordinator, True) == 12
        coordinator.client.patch_virtual_device.assert_awaited_once()

    @pytest.mark.asyncio
    async def test_the_store_is_trusted_when_it_has_the_bridge(self):
        coordinator = _coordinator({12: _installed()})
        await ensure_bridge(coordinator, True)
        coordinator.client.get_virtual_devices.assert_not_awaited()


class TestTwoInstancesInstallingTogether:
    @staticmethod
    def _listing(*ids):
        return [{"id": i, "integration_uid": BRIDGE_UID} for i in ids]

    @pytest.mark.asyncio
    async def test_the_later_copy_is_removed_and_the_older_one_used(self):
        coordinator = _coordinator()
        coordinator.client.get_virtual_devices = AsyncMock(side_effect=[[], self._listing(12, 93)])
        assert await ensure_bridge(coordinator, True) == 12
        coordinator.client.delete_virtual_device.assert_awaited_once_with(93)
        assert 93 not in coordinator.virtual_devices
        assert coordinator.virtual_devices[12]["id"] == 12

    @pytest.mark.asyncio
    async def test_the_older_copy_keeps_its_own(self):
        coordinator = _coordinator()
        coordinator.client.get_virtual_devices = AsyncMock(side_effect=[[], self._listing(93, 120)])
        assert await ensure_bridge(coordinator, True) == 93
        coordinator.client.delete_virtual_device.assert_not_awaited()

    @pytest.mark.asyncio
    async def test_a_failing_second_listing_keeps_what_was_created(self):
        coordinator = _coordinator()
        coordinator.client.get_virtual_devices = AsyncMock(
            side_effect=[[], SinumConnectionError("503")]
        )
        assert await ensure_bridge(coordinator, True) == 93
        coordinator.client.delete_virtual_device.assert_not_awaited()

    @pytest.mark.asyncio
    async def test_a_failing_delete_still_uses_the_older_copy(self, caplog):
        coordinator = _coordinator()
        coordinator.client.get_virtual_devices = AsyncMock(side_effect=[[], self._listing(12, 93)])
        coordinator.client.delete_virtual_device = AsyncMock(side_effect=SinumConnectionError("x"))
        with caplog.at_level(logging.WARNING):
            assert await ensure_bridge(coordinator, True) == 12
        assert "duplicate" in caplog.text
