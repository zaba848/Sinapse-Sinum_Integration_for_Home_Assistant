"""Switching the bridge off removes its entities and device from the registries."""

from __future__ import annotations

from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.sinum.const import DOMAIN
from custom_components.sinum.lifecycle import remove_bridge_registry_entries


def _device(dev_reg: dr.DeviceRegistry, key: str) -> dr.DeviceEntry | None:
    # Through the entry: newer Home Assistant deprecates async_get_device and `devices` as a mapping,
    # and fails the test that uses them.
    devices = dr.async_entries_for_config_entry(dev_reg, "e1")
    return next((d for d in devices if (DOMAIN, key) in d.identifiers), None)


async def test_bridge_entities_and_device_go_and_the_rest_stays(hass):
    entry = MockConfigEntry(domain=DOMAIN, entry_id="e1", data={})
    entry.add_to_hass(hass)
    dev_reg, ent_reg = dr.async_get(hass), er.async_get(hass)
    bridge_dev = dev_reg.async_get_or_create(
        config_entry_id="e1", identifiers={(DOMAIN, "e1_bridge")}
    )
    hub_dev = dev_reg.async_get_or_create(config_entry_id="e1", identifiers={(DOMAIN, "e1_hub")})
    for domain, uid, device in (
        ("sensor", "e1_bridge_status", bridge_dev),
        ("event", "e1_bridge_event", bridge_dev),
        ("button", "e1_hub_reboot", hub_dev),
    ):
        ent_reg.async_get_or_create(domain, DOMAIN, uid, config_entry=entry, device_id=device.id)

    remove_bridge_registry_entries(hass, "e1")

    assert ent_reg.async_get_entity_id("sensor", DOMAIN, "e1_bridge_status") is None
    assert ent_reg.async_get_entity_id("event", DOMAIN, "e1_bridge_event") is None
    assert _device(dev_reg, "e1_bridge") is None
    assert ent_reg.async_get_entity_id("button", DOMAIN, "e1_hub_reboot") is not None
    assert _device(dev_reg, "e1_hub") is not None


async def test_nothing_to_remove_is_fine(hass):
    remove_bridge_registry_entries(hass, "unknown")
