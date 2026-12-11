"""Parent devices the hub no longer lists leave the registries.

Parent devices come from ``/api/v1/parent-devices`` as one flat list, not as a
bus store, so the bus cleanup never saw them: a parent removed on the hub (while
Home Assistant was off, or while it ran) stayed in the device registry, and
Home Assistant restored its connectivity, problem and update entities as
``unavailable`` on every start (45 such entities on a lab installation).
"""

from __future__ import annotations

import pytest
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.sinum.api import SinumConnectionError
from custom_components.sinum.const import DOMAIN
from tests.test_full_platform_setup import _build_entry, _setup

pytestmark = [
    pytest.mark.slow,
    pytest.mark.filterwarnings(
        "ignore:coroutine 'AsyncMockMixin._execute_mock_call' was never awaited:RuntimeWarning"
    ),
]

ENTRY_ID = "parent_cleanup_entry"
WTP_1 = {"class": "wtp_parent_device", "id": 1, "name": "WTP module", "status": "online"}
SBUS_109 = {
    "class": "sbus_parent_device",
    "id": 109,
    "name": "SBUS extension",
    "status": "online",
    "has_messages": True,
    "version": "2.0.1",
}


def _key(parent: dict) -> str:
    return f"{ENTRY_ID}_parent_{parent['class']}_{parent['id']}"


def _register_parent_from_an_earlier_run(hass, entry, parent: dict) -> None:
    device = dr.async_get(hass).async_get_or_create(
        config_entry_id=entry.entry_id, identifiers={(DOMAIN, _key(parent))}
    )
    ent_reg = er.async_get(hass)
    for platform, suffix in (
        ("binary_sensor", ""),
        ("binary_sensor", "_problem"),
        ("update", "_update"),
    ):
        ent_reg.async_get_or_create(
            platform,
            DOMAIN,
            f"{_key(parent)}{suffix}",
            config_entry=entry,
            device_id=device.id,
        )


def _has_device(hass, parent: dict) -> bool:
    # Through the entry: newer Home Assistant deprecates async_get_device and `devices` as a mapping,
    # and fails the test that uses them.
    devices = dr.async_entries_for_config_entry(dr.async_get(hass), ENTRY_ID)
    return any((DOMAIN, _key(parent)) in device.identifiers for device in devices)


def _entity_uids(hass, parent: dict) -> set[str]:
    return {
        entry.unique_id
        for entry in er.async_entries_for_config_entry(er.async_get(hass), ENTRY_ID)
        if entry.unique_id.startswith(_key(parent))
    }


async def _refresh(hass, entry) -> None:
    await entry.runtime_data.async_refresh()
    await hass.async_block_till_done()


async def test_a_parent_removed_before_the_start_leaves_the_registries(
    hass, enable_custom_integrations, mock_client
):
    entry = _build_entry(entry_id=ENTRY_ID)
    entry.add_to_hass(hass)
    _register_parent_from_an_earlier_run(hass, entry, SBUS_109)
    mock_client.get_parent_devices.return_value = [dict(WTP_1)]

    await _setup(hass, entry, mock_client)
    await _refresh(hass, entry)
    await _refresh(hass, entry)

    assert not _has_device(hass, SBUS_109)
    assert _entity_uids(hass, SBUS_109) == set()
    assert _has_device(hass, WTP_1)
    assert _entity_uids(hass, WTP_1) == {_key(WTP_1)}


async def test_a_parent_removed_while_running_leaves_the_registries(
    hass, enable_custom_integrations, mock_client
):
    entry = _build_entry(entry_id=ENTRY_ID)
    mock_client.get_parent_devices.return_value = [dict(WTP_1), dict(SBUS_109)]
    await _setup(hass, entry, mock_client)
    assert _has_device(hass, SBUS_109)
    assert len(_entity_uids(hass, SBUS_109)) == 3

    mock_client.get_parent_devices.return_value = [dict(WTP_1)]
    await _refresh(hass, entry)
    await _refresh(hass, entry)

    assert not _has_device(hass, SBUS_109)
    assert _entity_uids(hass, SBUS_109) == set()
    assert _has_device(hass, WTP_1)


async def test_one_short_parent_list_removes_nothing(hass, enable_custom_integrations, mock_client):
    # A hub can answer once without some parents (a bus service restarting); parent entities are
    # built only at setup, so removing them on one short answer would lose them until a reload.
    entry = _build_entry(entry_id=ENTRY_ID)
    mock_client.get_parent_devices.return_value = [dict(WTP_1), dict(SBUS_109)]
    await _setup(hass, entry, mock_client)

    mock_client.get_parent_devices.return_value = [dict(WTP_1)]
    await _refresh(hass, entry)
    mock_client.get_parent_devices.return_value = [dict(WTP_1), dict(SBUS_109)]
    await _refresh(hass, entry)
    mock_client.get_parent_devices.return_value = [dict(WTP_1)]
    await _refresh(hass, entry)

    assert _has_device(hass, SBUS_109)
    assert len(_entity_uids(hass, SBUS_109)) == 3


async def test_another_integrations_entity_on_a_removed_parent_is_kept(
    hass, enable_custom_integrations, mock_client
):
    # A helper the user linked to the parent device belongs to another config entry: it stays,
    # only unlinked from the device, on every supported Home Assistant version.
    entry = _build_entry(entry_id=ENTRY_ID)
    mock_client.get_parent_devices.return_value = [dict(WTP_1), dict(SBUS_109)]
    await _setup(hass, entry, mock_client)
    helper_entry = MockConfigEntry(domain="template", entry_id="helper_entry")
    helper_entry.add_to_hass(hass)
    parent = next(
        device
        for device in dr.async_entries_for_config_entry(dr.async_get(hass), ENTRY_ID)
        if (DOMAIN, _key(SBUS_109)) in device.identifiers
    )
    ent_reg = er.async_get(hass)
    helper = ent_reg.async_get_or_create(
        "sensor", "template", "helper_on_parent", config_entry=helper_entry, device_id=parent.id
    )

    mock_client.get_parent_devices.return_value = [dict(WTP_1)]
    await _refresh(hass, entry)
    await _refresh(hass, entry)

    assert not _has_device(hass, SBUS_109)
    kept = ent_reg.async_get(helper.entity_id)
    assert kept is not None
    assert kept.device_id is None


async def test_an_unreadable_parent_list_removes_nothing(
    hass, enable_custom_integrations, mock_client
):
    entry = _build_entry(entry_id=ENTRY_ID)
    mock_client.get_parent_devices.return_value = [dict(WTP_1), dict(SBUS_109)]
    await _setup(hass, entry, mock_client)

    mock_client.get_parent_devices.side_effect = SinumConnectionError("timeout")
    await _refresh(hass, entry)
    await _refresh(hass, entry)

    assert _has_device(hass, SBUS_109)
    assert len(_entity_uids(hass, SBUS_109)) == 3
    assert entry.runtime_data.parent_devices == [WTP_1, SBUS_109]


async def test_an_empty_parent_list_removes_nothing(hass, enable_custom_integrations, mock_client):
    entry = _build_entry(entry_id=ENTRY_ID)
    mock_client.get_parent_devices.return_value = [dict(WTP_1), dict(SBUS_109)]
    await _setup(hass, entry, mock_client)

    mock_client.get_parent_devices.return_value = []
    await _refresh(hass, entry)

    assert _has_device(hass, WTP_1)
    assert _has_device(hass, SBUS_109)


async def test_bus_devices_are_not_touched_by_the_parent_cleanup(
    hass, enable_custom_integrations, mock_client
):
    entry = _build_entry(entry_id=ENTRY_ID)
    mock_client.get_parent_devices.return_value = [dict(WTP_1), dict(SBUS_109)]
    await _setup(hass, entry, mock_client)
    devices_before = {
        identifier
        for device in dr.async_entries_for_config_entry(dr.async_get(hass), ENTRY_ID)
        for identifier in device.identifiers
    }

    mock_client.get_parent_devices.return_value = [dict(WTP_1)]
    await _refresh(hass, entry)
    await _refresh(hass, entry)

    devices_after = {
        identifier
        for device in dr.async_entries_for_config_entry(dr.async_get(hass), ENTRY_ID)
        for identifier in device.identifiers
    }
    assert devices_before - devices_after == {(DOMAIN, _key(SBUS_109))}
