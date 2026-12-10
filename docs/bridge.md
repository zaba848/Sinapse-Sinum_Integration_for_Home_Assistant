# Home Assistant bridge

The integration installs one **custom device** on every hub it connects to: **Home Assistant bridge**. It is written in Lua (`lua_scripts/ha_bridge_device.lua`) and works in both directions without any address, port or webhook:

- **Home Assistant to the hub**: push notifications (`notify`) and calls into your own Lua functions (`call`). The integration sends them as commands of the device (`POST /api/v1/devices/virtual/<id>/command/<name>`).
- **Hub to Home Assistant**: a hub script writes an event into the bridge, and Home Assistant receives it over the WebSocket it already reads.

The hub API has no REST endpoint for push notifications (firmware 1.26); the bridge is how `notify.*` and `sinum.send_notification` reach the Sinum app.

## What gets installed

| Item | Detail |
|---|---|
| Device | custom device `Home Assistant bridge`, variant `generic`, found by `integration_uid` (`ha-bridge`), so several Home Assistant instances share one bridge |
| Install | on setup, for every entry, new or existing (option **Install the Home Assistant bridge on the hub**, on by default) |
| Update | the Lua and the version are replaced when the integration ships a newer bridge; your `ha_functions` extension and anything you added to the elements are kept |
| Safety | every handler catches its own errors, the device is never banned, notifications are capped at 10 per minute |
| Removal | never automatic. Service `sinum.remove_bridge`, or delete the device in the Sinum app (turn the option off first, otherwise the next setup installs it again). With the option off the bridge's entities and device are removed from Home Assistant too |

A hub that refuses the device (older firmware, a token without write rights) costs one warning in the log and nothing else; everything else keeps working. Tested on firmware 1.26.0-alpha.7, alpha.9 and alpha.10.

Home Assistant follows the device on the hub: when it is deleted in the Sinum app, the next poll (30 s by default) notices, notifications fall back to the REST endpoint and `sinum.install_bridge` puts it back. A device recreated under another id is picked up the same way. Before it creates one, the integration asks the hub for the current list, so a hub that is slow at startup does not end up with two bridges.

## Home Assistant to the hub

### Notifications

`notify.<hub>_notification` and the service `sinum.send_notification` go through the bridge:

```yaml
service: sinum.send_notification
data:
  title: "Front door"          # up to 65 characters
  message: "Open for 10 minutes."   # up to 500 characters
  level: warning               # info (default), warning or error
  users: [1, 3]                # Sinum user IDs; everyone when left out
```

The hub answers before the Lua handler has run, so a refused push (for example the rate limit) shows in the **Status** sensor of the bridge device, not as an error in the service call. Without the bridge the integration falls back to the old REST endpoint, which firmware 1.26 does not have; that endpoint cannot address users, so a call with `users` fails with an error instead of reaching everyone.

### Calling your own Lua functions

The bridge has a Lua extension named `ha_functions` (Sinum app: the device's Lua extensions). It starts with one example, `ping`. Add your own functions to the table it returns; the integration never overwrites it:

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

The **Hub event** entity (`event.home_assistant_bridge_hub_event`) fires `hub_event` with the attributes `name`, `payload`, `seq` and `time`. A payload that does not fit the 512 characters of a text element is dropped and the event carries `truncated: true`.

```yaml
trigger:
  - platform: state
    entity_id: event.home_assistant_bridge_hub_event
condition:
  - "{{ trigger.to_state.attributes.name == 'doorbell' }}"
```

## Entities and services

| Entity | Purpose |
|---|---|
| `sensor.home_assistant_bridge_status` (diagnostic) | outcome of the last command: `#<n> <command> ok or error: <detail>` |
| `event.home_assistant_bridge_hub_event` | events sent by hub scripts |

| Service | Purpose |
|---|---|
| `sinum.send_notification` | push through the bridge (`level`, `users`) |
| `sinum.call_hub_function` | run a function of `ha_functions` (administrators only) |
| `sinum.install_bridge` / `sinum.remove_bridge` | install or delete the device and switch the option (administrators only); the entry reloads |

## Limits worth knowing

- The hub ignores a command whose value equals the current one for text elements, so every event carries a counter (`seq`).
- A command argument is one JSON string; very long ones work (4000 characters were tried), but an object or array in place of the string is ignored by the hub.
- The status element shows only the last command; two commands in quick succession overwrite each other.
- The diagnostics file shows the bridge id and version, but never the Lua of a custom device (yours may contain keys or PINs); it lists only its length.
