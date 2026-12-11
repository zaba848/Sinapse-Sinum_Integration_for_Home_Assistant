"""One stale cleanup per refresh that found removed devices.

Every WebSocket frame runs every coordinator listener. While ``removed_ids`` was not empty, each frame until the
next poll scheduled one more cleanup, and each cleanup walks the whole entity registry of the entry.
"""

from __future__ import annotations

from unittest.mock import AsyncMock, patch

import pytest

from tests.test_full_platform_setup import _build_entry, _setup

pytestmark = [
    pytest.mark.slow,
    pytest.mark.filterwarnings(
        "ignore:coroutine 'AsyncMockMixin._execute_mock_call' was never awaited:RuntimeWarning"
    ),
]


async def test_a_removal_schedules_one_cleanup_and_later_frames_none(
    hass, enable_custom_integrations, mock_client
):
    entry = _build_entry(entry_id="cleanup_once_entry")
    await _setup(hass, entry, mock_client)
    coordinator = entry.runtime_data
    listed = mock_client.get_virtual_devices.return_value
    mock_client.get_virtual_devices.return_value = listed[1:]

    with patch("custom_components.sinum._cleanup_stale_entities", AsyncMock()) as cleanup:
        await coordinator.async_refresh()
        await hass.async_block_till_done()
        for _ in range(10):
            coordinator.async_set_pushed_data(coordinator.data)
        await hass.async_block_till_done()

    assert coordinator.removed_ids["virtual"] == frozenset({listed[0]["id"]})
    assert cleanup.await_count == 1


async def test_a_refresh_without_removals_schedules_no_cleanup(
    hass, enable_custom_integrations, mock_client
):
    entry = _build_entry(entry_id="cleanup_once_entry")
    await _setup(hass, entry, mock_client)

    with patch("custom_components.sinum._cleanup_stale_entities", AsyncMock()) as cleanup:
        await entry.runtime_data.async_refresh()
        await hass.async_block_till_done()

    cleanup.assert_not_awaited()
