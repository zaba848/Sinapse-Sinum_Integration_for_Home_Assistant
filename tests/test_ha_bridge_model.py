"""The Home Assistant bridge device model: what is created, found and updated on a hub."""

from __future__ import annotations

from pathlib import Path

from custom_components.sinum._bridge_model import (
    bridge_is_outdated,
    build_bridge_device,
    find_bridge,
    update_payload,
)
from custom_components.sinum.const import (
    BRIDGE_EXTENSION_NAME,
    BRIDGE_UID,
    BRIDGE_VERSION,
)
from custom_components.sinum.lua_ha_bridge import BRIDGE_LUA

ROOT = Path(__file__).resolve().parent.parent


def test_embedded_lua_is_the_shipped_script():
    """HACS installs ship only custom_components/, so the script is embedded; keep both equal."""
    shipped = (ROOT / "lua_scripts" / "ha_bridge_device.lua").read_text(encoding="utf-8")
    assert shipped == BRIDGE_LUA


class TestBuildBridgeDevice:
    def test_marks_the_device_as_integration_managed(self):
        device = build_bridge_device()
        assert device["type"] == "custom_device"
        assert device["variant"] == "generic"
        assert device["integration_uid"] == BRIDGE_UID
        assert device["integration_version"] == BRIDGE_VERSION
        assert device["version"] == BRIDGE_VERSION
        assert device["enabled"] is True

    def test_never_bans_the_bridge(self):
        assert build_bridge_device()["bannable"] is False

    def test_carries_the_lua_and_the_user_extension(self):
        device = build_bridge_device()
        assert device["lua"] == BRIDGE_LUA
        extension = device["lua_extensions"][0]
        assert extension["name"] == BRIDGE_EXTENSION_NAME
        assert "return {" in extension["script"]

    def test_has_status_and_event_text_elements_with_distinct_uuids(self):
        elements = build_bridge_device()["elements"]
        assert [e["name"] for e in elements] == ["status", "event"]
        assert all(e["type"] == "text" and e["on_change"] == "" for e in elements)
        assert len({e["uuid"] for e in elements}) == 2

    def test_each_call_gets_fresh_uuids(self):
        first = build_bridge_device()["elements"][0]["uuid"]
        assert build_bridge_device()["elements"][0]["uuid"] != first


class TestFindBridge:
    def test_finds_by_integration_uid_in_a_dict_store(self):
        store = {
            3: {"id": 3, "integration_uid": "other"},
            9: {"id": 9, "integration_uid": BRIDGE_UID},
        }
        assert find_bridge(store)["id"] == 9

    def test_returns_none_when_absent_or_uid_empty(self):
        assert find_bridge({1: {"id": 1, "integration_uid": ""}, 2: {"id": 2}}) is None
        assert find_bridge({}) is None

    def test_ignores_non_dict_entries(self):
        assert find_bridge({1: None}) is None


class TestBridgeIsOutdated:
    def test_the_bridge_of_v0_10_0_is_replaced(self):
        """Hubs that run the 1.0.0 bridge get the fixed Lua (no raise from a changed element)."""
        assert bridge_is_outdated({"integration_version": "1.0.0"})

    def test_older_versions_are_outdated(self):
        assert bridge_is_outdated({"integration_version": "0.9.9"})
        assert bridge_is_outdated({"integration_version": ""})
        assert bridge_is_outdated({})

    def test_same_or_newer_versions_are_left_alone(self):
        assert not bridge_is_outdated({"integration_version": BRIDGE_VERSION})
        assert not bridge_is_outdated({"integration_version": "99.0.0"})

    def test_unparsable_versions_count_as_outdated(self):
        assert bridge_is_outdated({"integration_version": "abc"})
        assert bridge_is_outdated({"integration_version": "1.x.0"})


class TestUpdatePayload:
    def _existing(self):
        return {
            "id": 7,
            "elements": [
                {"name": "status", "uuid": "u-status", "value": "#4 ok", "type": "text"},
                {"name": "mine", "uuid": "u-mine", "value": "keep", "type": "text"},
            ],
        }

    def test_replaces_code_and_versions_only(self):
        payload = update_payload(self._existing())
        assert set(payload) == {"lua", "elements", "integration_version", "version"}
        assert payload["lua"] == BRIDGE_LUA
        assert payload["integration_version"] == payload["version"] == BRIDGE_VERSION

    def test_keeps_existing_elements_and_their_uuids(self):
        elements = {e["name"]: e for e in update_payload(self._existing())["elements"]}
        assert elements["status"]["uuid"] == "u-status"
        assert elements["status"]["value"] == "#4 ok"
        assert elements["mine"]["value"] == "keep"

    def test_adds_the_elements_that_are_missing(self):
        names = [e["name"] for e in update_payload(self._existing())["elements"]]
        assert names == ["status", "mine", "event"]

    def test_works_when_the_device_has_no_elements_key(self):
        names = [e["name"] for e in update_payload({"id": 1})["elements"]]
        assert names == ["status", "event"]
