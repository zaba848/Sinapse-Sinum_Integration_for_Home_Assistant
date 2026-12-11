# Home Assistant bridge

The integration installs one **custom device** on every hub it connects to: **Home Assistant bridge**. It is written in Lua (`lua_scripts/ha_bridge_device.lua`) and works in both directions without any address, port or webhook:

- **Home Assistant to the hub**: push notifications (`notify`) and calls into your own Lua functions (`call`). The integration sends them as commands of the device (`POST /api/v1/devices/virtual/<id>/command/<name>`).
- **Hub to Home Assistant**: a hub script writes an event into the bridge, and Home Assistant receives it over the WebSocket transport (on by default).

The hub API has no REST endpoint for push notifications (firmware 1.26); the bridge is how `notify.*` and `sinum.send_notification` reach the Sinum app.

## What gets installed

| Item | Detail |
|---|---|
| Device | custom device `Home Assistant bridge`, variant `generic`, found by `integration_uid` (`ha-bridge`), so several Home Assistant instances share one bridge |
| Install | on setup, for every entry, new or existing (option **Install the Home Assistant bridge on the hub**, on by default) |
| Update | the Lua and the version are replaced when the integration ships a newer bridge; your `ha_functions` extension and anything you added to the elements are kept |
| Safety | every handler catches its own errors, the device is never banned, notifications are capped at 10 per minute |
| Removal | never automatic. Service `sinum.remove_bridge`, or delete the device in the Sinum app (turn the option off first, otherwise the next setup installs it again). Either way your `ha_functions` extension is deleted with the device: keep a copy of your code. A new install brings back only the `ping` example. With the option off the bridge's entities and device are removed from Home Assistant too |

A hub that refuses the device (older firmware, a token without write rights) costs one warning in the log and nothing else; everything else keeps working.

Home Assistant follows the device on the hub: when it is deleted in the Sinum app, the next poll (30 s by default) notices, notifications fall back to the REST endpoint and `sinum.install_bridge` installs a new one. A device recreated under another id is picked up the same way. Before it creates one, the integration asks the hub for the current list, so a hub that is slow at startup does not end up with two bridges.

A live test on firmware 1.26.0-alpha.7, alpha.9 and alpha.10 installed the bridge, pushed to one user, received an event sent through the REST command endpoint, ran a Lua function, hit the push limit and deleted the device. Adopting an existing bridge after a restart, following a device deleted in the Sinum app, events sent from hub Lua scripts and a hub that refuses the device are covered by unit tests only.

## Home Assistant to the hub

### Notifications

`notify.<hub>_notification` and the service `sinum.send_notification` go through the bridge:

```yaml
service: sinum.send_notification
data:
  title: "Front door"          # up to 65 bytes
  message: "Open for 10 minutes."   # up to 500 bytes
  level: warning               # info (default), warning or error
  users: [1, 3]                # Sinum user IDs; everyone when left out
  entry_id: "<config entry id>"   # this hub only; every loaded hub when left out
```

Without `entry_id` the service sends through every loaded hub; with it, through that hub only. Sinum user IDs belong to one hub, so with several hubs set `entry_id` when you use `users`.

The hub answers before the Lua handler has run, so a refused push (for example the rate limit) shows in the **Status** sensor of the bridge device, not as an error in the service call. An empty title is sent as "Sinum", because the bridge drops a push without one. Hub and connection errors, a rejected token included, fail the call with a readable error, which `continue_on_error` in an automation can skip. Without the bridge the integration falls back to the old REST endpoint. That endpoint cannot address users, so a call with `users` fails with an error instead of reaching everyone. On a hub without that endpoint (firmware 1.26) the call fails with an error that points at the bridge: turn it on in the options or call `sinum.install_bridge`.

### Calling your own Lua functions

The bridge has a Lua extension named `ha_functions` (Sinum app: the device's Lua extensions). It starts with one example, `ping`. Add your own functions to the table it returns; bridge updates never touch it:

```lua
return {
  ping = function(argument)
    return "pong " .. tostring(argument)
  end,
  garage = function(argument)
    virtual[40]:call("open")   -- any hub Lua
    return "opening"
  end,
}
```

Deleting the bridge (`sinum.remove_bridge`, or deleting the device in the Sinum app) deletes this extension with it, and a new install brings back only `ping`. Keep a copy of your own code.

Call one from Home Assistant (administrators only) and read the result in the **Status** sensor:

```yaml
service: sinum.call_hub_function
data:
  function: ping
  argument: "from Home Assistant"
```

## Hub to Home Assistant

A hub script (scene, automation or another custom device) sends an event by calling the bridge. `<id>` is shown as `bridge.device_id` in the integration diagnostics:

```lua
virtual[<id>]:call("event", JSON:encode({
  name = "doorbell",
  payload = { floor = 2 },
}))
```

The id changes whenever the bridge is created again: after `sinum.remove_bridge` and a new install, after the device is deleted in the Sinum app, or when another Home Assistant instance installs it anew. Home Assistant follows the new id on its own; in hub scripts, update `virtual[<id>]` by hand.

The **Hub event** entity (`event.home_assistant_bridge_hub_event`) fires `hub_event` with the attributes `name`, `payload`, `seq` and `time`. When the event as JSON (`name`, `payload`, `seq` and `time`) is longer than 512 characters, the payload is dropped and the event carries `truncated: true`. The hub writes every letter outside ASCII in that JSON as a six-character escape (`ż` becomes `\u017c`), so Polish text fills the 512 characters faster.

```yaml
trigger:
  - platform: state
    entity_id: event.home_assistant_bridge_hub_event
condition:
  - "{{ trigger.to_state.attributes.name == 'doorbell' }}"
```

Events reach Home Assistant only over the WebSocket transport (option **Enable WebSocket real-time transport**, on by default). Polling and the MQTT bridge do not deliver them: with that option off the **Hub event** entity exists but never fires. An event sent while the WebSocket is disconnected, for example during a reconnect, is lost: polling does not replay events.

## Entities and services

| Entity | Purpose |
|---|---|
| `sensor.home_assistant_bridge_status` (diagnostic) | outcome of the last command: `#<n> <command> ok or error: <detail>` |
| `event.home_assistant_bridge_hub_event` | events sent by hub scripts |

| Service | Purpose |
|---|---|
| `sinum.send_notification` | push through the bridge (`level`, `users`); with `entry_id` through that hub only, without it through every loaded hub |
| `sinum.call_hub_function` | run a function of `ha_functions` (administrators only) |
| `sinum.install_bridge` / `sinum.remove_bridge` | install or delete the device and switch the option (administrators only); the entry reloads. Deleting the device deletes your `ha_functions` code too |

## Limits worth knowing

- The hub ignores a command whose value equals the current one for text elements, so every event carries a counter (`seq`).
- A command argument is one JSON string; very long ones work (4000 characters were tried), but an object or array in place of the string is ignored by the hub.
- Notification limits count bytes of UTF-8 text, not characters: title 65, message 500. The hub refuses a longer push (measured on firmware 1.26.0), so the bridge cuts the text instead. A Polish letter with a diacritic (ą, ł, ż and the like) takes two bytes, so a Polish title is cut earlier, at 32 such letters; a cut never splits a letter. The bridge's own limits count bytes too: event name 64, function result 200.
- A text element of the hub holds 512 characters (Polish letters count once there); a longer value is refused.
- The status element shows only the last command; two commands in quick succession overwrite each other.
- If the Event element is deleted or changed in the Sinum app, a hub event that cannot be written shows as an error in Status instead of reaching nobody (since bridge 1.0.1). Deleted elements come back with the next bridge update.
- The diagnostics file shows the bridge id and version, but never the Lua of a custom device (yours may contain keys or PINs); it lists only its length.
