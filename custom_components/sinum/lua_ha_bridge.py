"""Embedded Lua for the Home Assistant bridge custom device.

HACS installations ship only ``custom_components/sinum``, so the canonical script lives here;
``lua_scripts/ha_bridge_device.lua`` is the same text for reading, and a test keeps them equal.
"""

from __future__ import annotations

BRIDGE_LUA = r"""-- Home Assistant bridge for Sinum hubs (custom device, variant "generic").
-- Managed by the Sinum integration for Home Assistant: it installs this device and replaces
-- this code when the bridge version changes. Do not edit it here; put your own functions in
-- the "ha_functions" Lua extension of this device, which the integration never overwrites.
--
-- Commands (POST /api/v1/devices/virtual/<id>/command/<name> with {"<name>": "<json string>"},
-- or from a hub script: virtual[<id>]:call("<name>", JSON:encode({...}))):
--   notify  {"title", "message", "level" = info|warning|error, "users" = id or [ids]}
--           sends a push notification (title up to 65, message up to 500 bytes: the hub refuses
--           longer ones, so the text is cut here instead of losing the push)
--   event   {"name", "payload"}  or a plain string
--           hub -> Home Assistant event, written to the "event" element
--   call    {"function", "argument"}
--           runs a function of the "ha_functions" extension: return { name = function(arg) ... end }
-- Every command writes its outcome to the "status" element. Nothing here raises: a failing
-- handler would count towards banning the device.

local BRIDGE_VERSION = "1.0.1"
local TITLE_MAX, MESSAGE_MAX, TEXT_MAX, RESULT_MAX = 65, 500, 512, 200
local RATE_WINDOW, RATE_MAX = 60, 10
local LEVELS = { info = true, warning = true, error = true }

local function clip(value, max)
  local text = tostring(value == nil and "" or value)
  if #text <= max then
    return text
  end
  text = text:sub(1, max)
  local i = #text
  while i > 0 do
    local byte = text:byte(i)
    if byte < 0x80 then
      break
    end
    if byte >= 0xC0 then
      local need = byte >= 0xF0 and 4 or (byte >= 0xE0 and 3 or 2)
      if #text - i + 1 < need then
        text = text:sub(1, i - 1)
      end
      break
    end
    i = i - 1
  end
  return text
end

local function decode(arg)
  if type(arg) ~= "string" then
    return nil, "the argument must be a JSON string"
  end
  local ok, value = pcall(function()
    return JSON:decode(arg)
  end)
  if not ok or type(value) ~= "table" then
    return nil, "invalid JSON"
  end
  return value
end

-- The element may have been removed or retyped in the Sinum app: a failed write returns false
-- instead of raising, so onInit and onCommand never end in a Lua error on the hub.
local function set_text(self, name, value)
  return (pcall(function()
    self:getElement(name):setValue("value", clip(value, TEXT_MAX), true)
  end))
end

function CustomDevice:report(command, ok, detail)
  self.seq = (self.seq or 0) + 1
  set_text(self, "status", "#" .. self.seq .. " " .. command .. (ok and " ok: " or " error: ") .. tostring(detail))
end

function CustomDevice:allowPush()
  local now = os.time()
  local kept = {}
  for _, sent in ipairs(self.pushes or {}) do
    local age = now - sent
    -- a negative age means the clock stepped back (NTP after a restart): forget that push
    if age >= 0 and age < RATE_WINDOW then
      kept[#kept + 1] = sent
    end
  end
  self.pushes = kept
  if #kept >= RATE_MAX then
    return false
  end
  kept[#kept + 1] = now
  return true
end

local function handle_notify(self, arg)
  local data, err = decode(arg)
  if not data then
    return false, err
  end
  local title = clip(data.title, TITLE_MAX)
  if title == "" then
    return false, "a title is required"
  end
  if not self:allowPush() then
    return false, "too many notifications, limit " .. RATE_MAX .. " per " .. RATE_WINDOW .. " s"
  end
  local level = LEVELS[data.level] and data.level or "info"
  notify[level](notify, title, clip(data.message, MESSAGE_MAX), data.users)
  return true, level
end

local function handle_event(self, arg)
  local data = decode(arg) or { name = tostring(arg) }
  local name = clip(data.name, 64)
  if name == "" then
    return false, "an event name is required"
  end
  self.events = (self.events or 0) + 1
  local body = { seq = self.events, name = name, payload = data.payload, time = os.time() }
  local text = JSON:encode(body)
  if #text > TEXT_MAX then
    body.payload = nil
    body.truncated = true
    text = JSON:encode(body)
  end
  if not set_text(self, "event", text) then
    return false, "the event element cannot be written"
  end
  return true, name
end

local function handle_call(self, arg)
  local data, err = decode(arg)
  if not data then
    return false, err
  end
  local loaded, functions = pcall(require, "ha_functions")
  if not loaded or type(functions) ~= "table" then
    return false, "the ha_functions extension is missing"
  end
  local fn = functions[data["function"]]
  if type(fn) ~= "function" then
    return false, "unknown function " .. clip(data["function"], 40)
  end
  local ran, result = pcall(fn, data.argument)
  return ran, clip(result, RESULT_MAX)
end

local HANDLERS = { notify = handle_notify, event = handle_event, call = handle_call }

function CustomDevice:onInit(reason)
  self:report("init", true, "bridge " .. BRIDGE_VERSION .. ", " .. tostring(reason))
end

function CustomDevice:onCommand(command, arg)
  local handler = HANDLERS[command]
  if not handler then
    self:report(clip(command, 40), false, "unknown command")
    return
  end
  local ran, ok, detail = pcall(handler, self, arg)
  if not ran then
    ok, detail = false, ok
  end
  self:report(command, ok, detail)
end
"""

# Created empty-handed on purpose: the integration never overwrites this extension, so the user's
# own functions survive bridge updates. Call them from Home Assistant with sinum.call_hub_function.
EXTENSION_LUA = r"""-- Functions Home Assistant can call through the bridge (service sinum.call_hub_function).
-- Add yours to the table; each receives the argument sent from Home Assistant and may return a text.
return {
  ping = function(argument)
    return "pong " .. tostring(argument)
  end,
}
"""
