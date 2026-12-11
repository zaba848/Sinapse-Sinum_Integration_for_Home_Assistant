"""Run the Home Assistant bridge custom device against a mocked Sinum Lua runtime.

Guards what the M0 spike measured on a hub: the handlers never raise (a failing handler counts
towards a ban), text elements hold at most 512 characters, notify limits are 65 and 500
characters, and an identical text value does not fire an event (so every event carries a counter).
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from custom_components.sinum.const import BRIDGE_VERSION
from custom_components.sinum.lua_ha_bridge import EXTENSION_LUA

lupa = pytest.importorskip("lupa")

ROOT = Path(__file__).resolve().parent.parent
LUA_FILE = ROOT / "lua_scripts" / "ha_bridge_device.lua"

_PRELUDE = r"""
CustomDevice = {}
elements = {}
pushes_sent = {}
broken = {}  -- element name -> "get" (getElement raises), "set" (setValue raises) or "gone" (nil)
function make_self()
  local self = setmetatable({}, {__index = CustomDevice})
  self.getElement = function(_, name)
    if broken[name] == "get" then error("no element " .. name) end
    if broken[name] == "gone" then return nil end
    return { setValue = function(_, prop, value, stop)
      if broken[name] == "set" then error("element " .. name .. " is not a text element") end
      elements[name] = { prop = prop, value = value, stop = stop }
    end }
  end
  return self
end
notify = {}
for _, level in ipairs({"info", "warning", "error"}) do
  notify[level] = function(_, title, body, users)
    pushes_sent[#pushes_sent + 1] = { level = level, title = title, body = body, users = users }
  end
end
ha_functions = {
  hello = function(arg) return "hi " .. tostring(arg) end,
  boom = function() error("boom") end,
}
function require(name)
  if name == "ha_functions" and not _G.no_extension then return ha_functions end
  error("module '" .. name .. "' not found")
end
"""


def _runtime():
    lua = lupa.LuaRuntime(unpack_returned_tuples=True)

    def decode(_, text):
        return _to_lua(lua, json.loads(text))

    def encode(_, value):
        return json.dumps(_to_py(value), sort_keys=True)

    lua.globals().JSON = lua.table_from({"decode": decode, "encode": encode})
    lua.execute(_PRELUDE)
    lua.execute(LUA_FILE.read_text(encoding="utf-8"))
    return lua


def _to_lua(lua, value):
    if isinstance(value, dict):
        return lua.table_from({k: _to_lua(lua, v) for k, v in value.items()})
    if isinstance(value, list):
        return lua.table_from([_to_lua(lua, v) for v in value])
    return value


def _to_py(value):
    if not lupa.lua_type(value):
        return value
    keys = list(value.keys())
    if keys and all(isinstance(k, int) for k in keys):
        return [_to_py(value[k]) for k in sorted(keys)]
    return {k: _to_py(v) for k, v in value.items()}


def _command(lua, command, arg):
    lua.execute("device = device or make_self()")
    lua.globals().device_command = lua.globals().device.onCommand
    lua.globals().device_command(lua.globals().device, command, arg)


def _status(lua) -> str:
    return lua.globals().elements["status"]["value"]


def _pushes(lua) -> list[dict]:
    return [dict(p) for p in lua.globals().pushes_sent.values()]


class TestFileAndVersion:
    def test_script_carries_the_bridge_version(self):
        assert f'BRIDGE_VERSION = "{BRIDGE_VERSION}"' in LUA_FILE.read_text(encoding="utf-8")

    def test_init_reports_the_version(self):
        lua = _runtime()
        lua.execute('device = make_self(); device:onInit("add")')
        assert _status(lua) == f"#1 init ok: bridge {BRIDGE_VERSION}, add"
        assert lua.globals().elements["status"]["stop"] is True


class TestNotify:
    def test_sends_a_push_with_level_and_users(self):
        lua = _runtime()
        arg = json.dumps({"title": "Door", "message": "open", "level": "warning", "users": [1, 3]})
        _command(lua, "notify", arg)
        push = _pushes(lua)[0]
        assert (push["level"], push["title"], push["body"]) == ("warning", "Door", "open")
        assert _to_py(push["users"]) == [1, 3]
        assert _status(lua) == "#1 notify ok: warning"

    def test_level_defaults_to_info_and_unknown_levels_too(self):
        lua = _runtime()
        _command(lua, "notify", json.dumps({"title": "a"}))
        _command(lua, "notify", json.dumps({"title": "b", "level": "critical"}))
        assert [p["level"] for p in _pushes(lua)] == ["info", "info"]

    def test_title_is_required(self):
        lua = _runtime()
        _command(lua, "notify", json.dumps({"message": "no title"}))
        assert _pushes(lua) == []
        assert _status(lua) == "#1 notify error: a title is required"

    def test_limits_title_and_message_without_splitting_a_character(self):
        lua = _runtime()
        title = (
            "ż" * 60
        )  # two bytes each: 120 bytes, cut at 65 bytes must not leave half a character
        _command(lua, "notify", json.dumps({"title": title, "message": "x" * 600}))
        push = _pushes(lua)[0]
        assert len(push["title"].encode()) <= 65
        push["title"].encode().decode("utf-8")  # still valid UTF-8
        assert len(push["body"]) == 500

    def test_rejects_arguments_that_are_not_a_json_object(self):
        lua = _runtime()
        _command(lua, "notify", "not json")
        _command(lua, "notify", 5)
        assert _pushes(lua) == []
        assert _status(lua) == "#2 notify error: the argument must be a JSON string"

    def test_rate_limit_stops_a_runaway_automation(self):
        lua = _runtime()
        for i in range(12):
            _command(lua, "notify", json.dumps({"title": f"n{i}"}))
        assert len(_pushes(lua)) == 10
        assert "too many notifications" in _status(lua)

    def test_a_clock_stepped_back_does_not_block_pushes(self):
        # the hub sets its clock over NTP after a restart; a step back must not keep the
        # last minute's pushes counted for an hour
        lua = _runtime()
        lua.execute("fake_now = 1800000000; os.time = function() return fake_now end")
        for i in range(10):
            _command(lua, "notify", json.dumps({"title": f"n{i}"}))
        lua.execute("fake_now = fake_now - 3600")
        _command(lua, "notify", json.dumps({"title": "after the step"}))
        assert _pushes(lua)[-1]["title"] == "after the step"
        assert _status(lua) == "#11 notify ok: info"


class TestEvent:
    def test_writes_a_json_event_with_a_counter(self):
        lua = _runtime()
        _command(lua, "event", json.dumps({"name": "doorbell", "payload": {"floor": 1}}))
        event = json.loads(lua.globals().elements["event"]["value"])
        assert (event["seq"], event["name"], event["payload"]) == (1, "doorbell", {"floor": 1})
        _command(lua, "event", json.dumps({"name": "doorbell"}))
        assert json.loads(lua.globals().elements["event"]["value"])["seq"] == 2

    def test_a_plain_string_is_the_event_name(self):
        lua = _runtime()
        _command(lua, "event", "boiler_off")
        assert json.loads(lua.globals().elements["event"]["value"])["name"] == "boiler_off"

    def test_empty_name_is_rejected(self):
        lua = _runtime()
        _command(lua, "event", json.dumps({"name": ""}))
        assert "event" not in dict(lua.globals().elements)
        assert _status(lua) == "#1 event error: an event name is required"

    def test_oversized_payload_is_dropped_and_marked(self):
        lua = _runtime()
        _command(lua, "event", json.dumps({"name": "big", "payload": "x" * 700}))
        text = lua.globals().elements["event"]["value"]
        assert len(text) <= 512
        assert json.loads(text)["truncated"] is True


class TestCall:
    def test_runs_a_function_of_the_extension(self):
        lua = _runtime()
        _command(lua, "call", json.dumps({"function": "hello", "argument": "world"}))
        assert _status(lua) == "#1 call ok: hi world"

    def test_unknown_function_and_failing_function_are_reported_not_raised(self):
        lua = _runtime()
        _command(lua, "call", json.dumps({"function": "nope"}))
        _command(lua, "call", json.dumps({"function": "boom"}))
        assert "#2 call error:" in _status(lua)
        assert "boom" in _status(lua)

    def test_missing_extension_is_reported(self):
        lua = _runtime()
        lua.execute("no_extension = true")
        _command(lua, "call", json.dumps({"function": "hello"}))
        assert _status(lua) == "#1 call error: the ha_functions extension is missing"

    def test_invalid_json_is_reported(self):
        lua = _runtime()
        _command(lua, "call", "{")
        assert _status(lua) == "#1 call error: invalid JSON"


class TestUnknownCommand:
    def test_unknown_commands_are_reported(self):
        lua = _runtime()
        _command(lua, "reboot", "")
        assert _status(lua) == "#1 reboot error: unknown command"

    def test_a_failing_handler_never_raises(self):
        lua = _runtime()
        lua.execute('notify.info = function() error("push backend down") end')
        _command(lua, "notify", json.dumps({"title": "t"}))
        assert "push backend down" in _status(lua)


class TestElementsChangedInTheApp:
    """Someone removes or retypes the status or event element in the Sinum app.

    Writing an element must never raise (the hub logs every Lua error of the device), and an
    event that never reached its element must not be reported as sent.
    """

    @pytest.mark.parametrize("how", ["get", "set", "gone"])
    def test_init_survives_a_broken_status_element(self, how):
        lua = _runtime()
        lua.globals().broken["status"] = how
        lua.execute('device = make_self(); device:onInit("add")')

    @pytest.mark.parametrize("how", ["get", "set", "gone"])
    def test_a_command_survives_a_broken_status_element(self, how):
        lua = _runtime()
        lua.globals().broken["status"] = how
        _command(lua, "notify", json.dumps({"title": "Door"}))
        _command(lua, "reboot", "")
        assert [p["title"] for p in _pushes(lua)] == ["Door"]

    @pytest.mark.parametrize("how", ["get", "set", "gone"])
    def test_an_event_that_cannot_be_written_is_reported_as_an_error(self, how):
        lua = _runtime()
        lua.globals().broken["event"] = how
        _command(lua, "event", json.dumps({"name": "doorbell"}))
        assert _status(lua).startswith("#1 event error: ")
        assert "event element" in _status(lua)


class TestExtensionExample:
    def test_the_shipped_extension_is_valid_lua_with_a_ping_function(self):
        table = lupa.LuaRuntime().execute(EXTENSION_LUA)
        assert table.ping("x") == "pong x"
