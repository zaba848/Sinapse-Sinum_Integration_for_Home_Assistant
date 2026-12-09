"""Execute the shipped Lua scripts against a mocked Sinum Lua runtime.

Guards behaviour defined by the Lua API manual v1.26.0:
- device IDs are only unique per bus, so the bridge must resolve the container
  from ``event.source.type``;
- ``floor.level`` no longer exists, so /sinapse/floors must not depend on it.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from custom_components.sinum.lua_mqtt_bridge import render

lupa = pytest.importorskip("lupa")

ROOT = Path(__file__).resolve().parent.parent

_PRELUDE = r"""
published = {}
function dev(props)
  return setmetatable({}, {__index = {getValue = function(self, k)
    local v = props[k]
    if v == nil then error("no property " .. k) end
    return v
  end}})
end
wtp  = { [5] = dev({id=5, type="blind_controller", name="W5", current_opening=10,
                     target_opening=10, configuration_completed=false,
                     labels={"percent_tilt_control"}, current_tilt=3}) }
sbus = { [5] = dev({id=5, type="relay", name="S5", state=true}) }
JSON = { encode = function(self, t) return t end }
mqtt_client = { [1] = { publish = function(self, topic, payload)
  published[#published + 1] = {topic, payload}
end } }
"""

_BRIDGES = {
    "embedded_template": render("sinum", 1),
    "lua_scripts_file": (ROOT / "lua_scripts" / "mqtt_bridge.lua").read_text(),
}


def _runtime():
    lua = lupa.LuaRuntime(unpack_returned_tuples=True)
    lua.execute(_PRELUDE)
    return lua


def _state_change(code: str, source: str) -> list[dict]:
    lua = _runtime()
    lua.execute(f'event = {{ type = "device_state_changed", source = {source} }}')
    lua.execute(code)
    return [dict(item[2]) for item in lua.globals().published.values()]


@pytest.mark.parametrize("code", _BRIDGES.values(), ids=_BRIDGES.keys())
class TestBridgeSourceResolution:
    def test_overlapping_id_resolves_to_event_bus(self, code):
        (payload,) = _state_change(code, '{ type = "sbus", id = 5 }')
        assert payload["source"] == "sbus"
        assert payload["name"] == "S5"

    def test_blind_fields_published(self, code):
        (payload,) = _state_change(code, '{ type = "wtp", id = 5 }')
        assert payload["source"] == "wtp"
        assert payload["configuration_completed"] is False
        assert payload["current_tilt"] == 3
        assert list(payload["labels"].values()) == ["percent_tilt_control"]

    def test_unknown_bus_is_not_misattributed(self, code):
        assert _state_change(code, '{ type = "tech", id = 5 }') == []

    def test_firmware_without_source_type_falls_back(self, code):
        (payload,) = _state_change(code, "{ id = 5 }")
        assert payload["source"] == "wtp"


def test_floors_endpoint_works_without_level_property():
    lua = _runtime()
    lua.execute(
        r"""
        routes = {}
        http_server = { on = function(self, method, path, fn) routes[path] = fn end }
        system = setmetatable({}, {__index = function() return function() return {} end end})
        floor = { [2] = dev({id=2, name="Pietro"}), [1] = dev({id=1, name="Parter"}) }
        """
    )
    lua.execute((ROOT / "lua_scripts" / "sinapse_api.lua").read_text())
    out: dict = {}
    res = lua.table_from({"body": lambda _self, body: out.setdefault("body", body)})
    lua.globals().routes["/sinapse/floors"](None, res)
    assert [dict(f)["id"] for f in out["body"].values()] == [1, 2]
