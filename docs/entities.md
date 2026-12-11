# Entity Reference — Sinapse / Sinum Integration

**[← Back to README](../README.md)** · **[Polski](entities.pl.md)**

---

## Contents

- [Platform Overview](#platform-overview)
- [Climate](#climate)
- [Sensor](#sensor)
- [Binary Sensor](#binary-sensor)
- [Switch](#switch)
- [Cover](#cover)
- [Light](#light)
- [Event — Physical Buttons](#event--physical-buttons)
- [Button — Sinum Scenes](#button--sinum-scenes)
- [Number](#number)
- [Update](#update)
- [Alarm Control Panel](#alarm-control-panel)
- [Camera](#camera)
- [Intercom and NVR — video bus](#intercom-and-nvr--video-bus)
- [EV Charger — OCPP](#ev-charger--ocpp)
- [Device Availability](#device-availability)

---

## Platform Overview

| Platform | Description | Buses |
|---|---|---|
| `climate` | Thermostats, fan coils, regulators, heat pump manager | Virtual, WTP, SBUS |
| `sensor` | Temperature, humidity, CO₂, energy, diagnostics, EV charger values, and more | Virtual, WTP, SBUS, LoRa, SLINK, Modbus, OCPP |
| `binary_sensor` | Flood, motion, opening, smoke, valve state, connectivity, EV charging state, intercom and NVR detections | WTP, SBUS, LoRa, OCPP, Video |
| `switch` | Relays, electric strike, valve pump, common valve, EV charging, intercom relay, NVR detection switches | Virtual, WTP, SBUS, LoRa, OCPP, Video |
| `cover` | Blind controllers, gates | Virtual, WTP, SBUS |
| `light` | Dimmers, RGB controllers | Virtual, WTP, SBUS |
| `event` | Physical button press events; Hub event ([Home Assistant bridge](bridge.md)) | WTP, SBUS, Virtual (bridge) |
| `button` | Sinum Lua scenes; Restart hub (hub device, disabled by default) | Hub-level |
| `number` | Lua environment variables, SBUS analog output | Virtual, SBUS |
| `update` | Parent device firmware tracker | Hub-level |
| `alarm_control_panel` | Alarm system | Hub-level |
| `camera` | IP/ONVIF cameras — RTSP stills + WebRTC live view | Hub-level |

---

## Climate

### Virtual Thermostat (`thermostat`)

Controls a virtual zone thermostat. 

- **HVAC modes**: `heat` / `off`
- **Temperature range**: read from hub (`target_temperature_minimum` / `target_temperature_maximum`); values outside range are clamped before sending
- **Current temperature**: shown when a physical sensor is associated; otherwise `unknown`
- **Unique ID format**: `{entry_id}_virtual_{device_id}`

### Fan Coil — WTP (`fan_coil`, `fan_coil_v2`)

Full HVAC control over a WTP fan coil unit.

- **HVAC modes**: `heat`, `cool`, `fan_only`, `off`
- **Fan modes**: `low`, `medium`, `high`
- **Target temperature**: write via REST PATCH

WTP fan coils also expose a valve-state `binary_sensor` entity (`is_on = valve open`).

### Fan Coil — SBUS (`fan_coil`)

Same as WTP fan coil above, but communicates over SBUS bus.

### Temperature Regulator (`temperature_regulator` — WTP and SBUS)

On/off heating regulator with temperature control.

- **HVAC modes**: `heat` / `off`
- **Target temperature**: read/write

### Heat Pump Manager (`heat_pump_manager`)

Manages a central heat pump installation group.

- **HVAC modes**: `heat`, `cool`, `off`
- **Target temperature**: applied to the managed group
- **Extra state attributes**: child thermostat states as diagnostic data

---

## Sensor

### Reading quality

Hub temperature/humidity sensors return `unknown` (not `0.0`) when:
- Raw hub value is `0` and the device has no physical sensor (`zero_is_unavailable = True`)
- Device reports `status = "offline"`
- Hub sentinel value `−3276.8` is present (SBUS internal "no reading" code)

This prevents phantom 0.0 °C readings on virtual thermostats without associated hardware.

### Sensor types

| Device class | Unit | Scale | Notes |
|---|---|---|---|
| Temperature | °C | ×0.1 | Raw value is °C × 10 |
| Humidity | %RH | ×0.1 | Raw value is %RH × 10 |
| CO₂ | ppm | ×1 | |
| Illuminance | lx | ×1 | |
| Pressure | hPa | ×0.1 | |
| PM2.5 | µg/m³ | ×1 | |
| PM10 | µg/m³ | ×1 | |
| IAQ index | — | ×1 | Air quality index |
| Power | W | ×1 | |
| Energy | kWh | ×0.001 | Raw value is Wh |
| Voltage | V | ×0.1 | |
| Current | A | ×0.01 | |
| Impulse count | — | ×1 | Cumulative counter |
| Analog input | V | mapped 0–10 V | SBUS 0–100 scale |
| Weather | — | — | Enum: clear, cloudy, rain, snow, … |

### Special sensors

**Hub diagnostics**: firmware version, API version, hub name, uptime — exposed as `sensor.sinum_*_hub_info_*` entities.

**Home Assistant bridge**: a custom device the integration installs on the hub, with a diagnostic **Status** sensor (outcome of the last command) and a **Hub event** entity (events sent by hub scripts). See [bridge.md](bridge.md).

**Hub restart**: a `button` (restart class, configuration category) on the hub device that calls `POST /system/reboot`. It is disabled by default, because a restart interrupts heating control for about a minute; the `sinum.reboot_hub` service does the same.

**Energy Center**: flow temperature, storage temperature, production stats — appear only when hub firmware exposes `/api/v1/energy-center/*`.

**Automation status**: `last_run` timestamp and `status` text for each Sinum automation script.

**Schedule summaries**: active period name and target temperature for thermal schedules.

**SBUS regulator target temp**: target temperature as a dedicated sensor (in addition to the climate entity).

### LoRa sensors

LoRa devices communicate over a low-power wireless network. Each physical device is grouped under a **parent device** (Lora device gateway) using HA's `via_device` mechanism — you see one device card per physical sensor, with all its entities listed together.

**Supported LoRa device types** (sensor + binary_sensor):

| Hub device type | Sensors | Binary sensors |
|---|---|---|
| `temperature_sensor` | temperature, battery %, signal % | — |
| `humidity_sensor` | humidity, battery %, signal % | — |
| `opening_sensor` | battery %, signal % | opening/contact |
| `flood_sensor` | battery %, signal % | flood |
| `smoke_sensor` | battery %, signal % | smoke |
| `relay` | — | — (switch entity) |
| `two_state_input_sensor` | battery %, signal % | two-state input |

**Device registry fields** (HA Settings → Devices):

| Field | Source | Example |
|---|---|---|
| Serial number | LoRa EUI (`eui` field) | `70B3D59BA000A200` |
| Firmware | `software_version` field | `ACW THO v4.x/v5.x` |
| Manufacturer | Fixed | `TECH Sterowniki` |
| Model | Hub device class | `Sinum LoRa Temperature Sensor` |

The EUI uniquely identifies the physical radio module and appears in HA's device registry under **Serial number**. This is useful for cross-referencing with the Sinum web UI or LoRa network server.

---

## Binary Sensor

| Device type | `is_on` meaning | Bus |
|---|---|---|
| `flood_sensor` | Flood detected | WTP, SBUS, LoRa |
| `motion_sensor` | Motion detected | WTP, SBUS |
| `opening_sensor` | Contact open | WTP, LoRa |
| `smoke_sensor` | Smoke detected | WTP, LoRa |
| `two_state_input_sensor` | Input active | WTP, SBUS |
| `fan_coil` valve state | Valve open | WTP |
| Parent device | Connected | Hub-level |

### Fan coil extra attributes

WTP fan coil binary sensors expose gear states as extra attributes:

```
gear_1_active: true
gear_2_active: false
gear_3_active: false
```

---

## Switch

Physical relays on WTP and SBUS buses, plus virtual relay integrators.

### Filtering

Relays tagged with the `managed_by_thermostat` label in Sinum are **excluded** from switch entities — they are controlled by the `climate` platform instead. This prevents double-control conflicts.

### Special types

| Type | Description |
|---|---|
| `relay_integrator` | Virtual relay (no physical bus) |
| `wicket` | Electric strike / door release |
| `valve_pump` | SBUS valve pump controller |
| `common_valve` | SBUS common valve |

---

## Cover

### Blind Controller — WTP (`blind_controller`)

- **Features**: open, close, stop, set position (0–100%), tilt when the hub reports `current_tilt`/`target_tilt`
- **State**: `open`, `closed`, `opening`, `closing`, `stopped`
- **Position tracking**: from hub `current_opening` field
- **Moving detection**: `is_opening` / `is_closing` compare `target_opening` vs `current_opening`
- **Restore on restart**: position and tilt restored from HA last-known state
- **Not calibrated**: when the hub reports `configuration_completed: false`, movement commands fail with a "not calibrated" error (the hub would ignore them); stop still works
- **Coarse positioning**: controllers without the `percent_opening_control` label only accept 0/50/100% — requested positions are snapped to the nearest step (also applies to SBUS)

### Blind Controller — Virtual Integrator (`blind_controller_integrator`)

Same features as WTP blind. State is `unknown` and position is `None` when no physical controllers are linked (hub configuration issue, not an integration bug).

### Gate — Virtual (`gate`)

- **Features**: open, close, stop
- **State machine**: open/close/opening/closing/stopped derived from hub `state` field
- **Position**: not supported (gates don't report position)

### SBUS Blind Controller (`blind_controller`)

- **Features**: open, close, stop, set position, optionally tilt (when `current_tilt`/`target_tilt` present)
- **Tilt detection**: automatic — entity supports `SET_TILT_POSITION` when tilt fields are present on the device

---

## Light

### Dimmer — WTP / SBUS (`dimmer`)

- **Features**: on/off, brightness 0–100%
- **Control**: REST PATCH to hub
- **Color mode**: `BRIGHTNESS`

### RGB Controller — WTP (`rgb_controller`)

- **Features**: on/off, brightness, RGB color, color temperature
- **Control**: documented device commands, `POST /devices/wtp/{id}/command/{command}` with `set_color`, `set_brightness`, `set_temperature`, `turn_on`, `turn_off`. `led_color`, `brightness`, `white_temperature` and `color_mode` are read-only outputs of the hub; a PATCH of the generic `color` property only recolours the device's widget in the Sinum app, it does not move the LED (checked on hardware, firmware 1.26.0-alpha.9)
- **Color mode**: `HS` for color, `COLOR_TEMP` for white temperature
- **Strips without white LEDs** (`led_strip_type` `rgb`): a color temperature is mixed from red, green and blue and sent as `set_color`
- **Command order**: switch on (when off), then color or temperature, then brightness
- **Effects**: the controller's user animations (`animations`, created in the Sinum app) are the light's effects, shown by name, plus `off`. Choosing one sends `activate_animation {"id": n}`; `off` sends `stop_animation` and the hub returns to the previous mode. A colour sent together with an effect is dropped, because it would end the animation. Checked on hardware (WTP and SBUS controllers, firmware 1.26.0)

### RGB Controller — SBUS (`rgb_controller`)

- **Features**: on/off, brightness, RGB color, color temperature
- **Control**: the same documented commands as the WTP controller, `POST /devices/sbus/{id}/command/{command}`, and the same effects
- **Upgrading**: versions up to 0.8.3 drove SBUS RGB controllers through a persistent Lua scene named `_ha_rgb_sbus_{id}`. The integration no longer uses or deletes them; remove those scenes in the Sinum app if you do not need them

### Backlight and widget colour (WTP and SBUS devices)

Devices that carry the `has_backlight` label (relays, dimmers and blind controllers of the WTP and SBUS buses; seen on all three lab boards) get four settings entities on their device page, all in the `config` category:

| Entity | Type | Hub property | Notes |
| --- | --- | --- | --- |
| Backlight mode | select | `backlight_mode` | `auto` (ambient light sensor), `fixed`, `off` |
| Backlight brightness | number, 0–100 % | `backlight_brightness` | writable only in `fixed` mode; in `auto` the hub answers HTTP 422, so the entity refuses the change with a clear message |
| Backlight colour (idle) | light, HS colour | `backlight_idle_color` | colour of the LEDs while the device is idle; black means off |
| Backlight colour (active) | light, HS colour | `backlight_active_color` | colour of the LEDs while the device is active; black means off |

**Widget colour** (Polish *Kolor kafelka*): a WTP or SBUS button that reports `color` also gets a light for that property. `color` is the tile colour in the Sinum app, not an LED; it was called "button backlight" in versions up to 0.8.4. The entity keeps its id, only its name changed.

All of these are written with a REST `PATCH` on the device. A light turned off writes `#000000` and turns back on to the colour it had.

### Virtual Dimmer / RGB Integrators

Virtual devices that aggregate physical dimmers or RGB controllers. Same control interface as their physical counterparts.

---

## Event — Physical Buttons

Physical WTP and SBUS buttons are exposed as **Event entities** (`event.sinum_*`). Each press fires a `pressed` event with the press type.

### How detection works

The coordinator compares two fields on each poll:

| Field | Meaning |
|---|---|
| `action` | Press type: `"single"`, `"double"`, `"hold"`, … |
| `buttons_count` | Cumulative press counter — increments on every press |

Both fields are compared to the previous poll. An event fires if either changes. `buttons_count` catches rapid same-type presses that would otherwise be missed.

### Press detection latency

| Transport | Typical latency |
|---|---|
| REST polling only | Up to 30 s (poll interval) |
| WebSocket enabled | < 1 s |
| MQTT bridge enabled | < 1 s |

### Event attributes

| Attribute | Example | Description |
|---|---|---|
| `action` | `"single"`, `"double"`, `"hold"` | Press type from hub |
| `buttons_count` | `42` | Cumulative hub-side counter |

### SBUS button limitation

SBUS buttons reset `action` to `""` immediately after a press. By the time the coordinator polls, the `action` field may already be empty. The press IS detected via `buttons_count`, but `action` will be `None` in the event. Enable WebSocket or MQTT for real-time action type on SBUS buttons.

### Automating button presses

**Option A — Device trigger (recommended for UI-based automations):**

```yaml
automation:
  - alias: "Button long press → Night scene"
    trigger:
      - platform: device
        domain: sinum
        device_id: !secret button_device_id
        type: pressed
        subtype: hold
    action:
      - service: scene.turn_on
        target:
          entity_id: scene.night
```

**Option B — State trigger:**

```yaml
automation:
  - alias: "Living room button → toggle lights"
    trigger:
      - platform: state
        entity_id: event.sinum_living_room_button
    action:
      - service: light.toggle
        target:
          area_id: living_room
```

**Option C — MQTT event (fastest, requires MQTT bridge):**

```yaml
automation:
  - alias: "Button via MQTT event"
    trigger:
      - platform: event
        event_type: sinum_button_event
    condition:
      - condition: template
        value_template: "{{ trigger.event.data.action == 'single' }}"
    action:
      - service: scene.turn_on
        target:
          entity_id: scene.evening
```

---

## Button — Sinum Scenes

Sinum scenes with type `code` appear as `button` entities. Pressing the button calls `POST /api/v1/scenes/{id}/activate`.

```yaml
service: button.press
target:
  entity_id: button.sinum_close_all_blinds
```

Only `code`-type scenes are exposed — status/trigger scenes are read-only (shown as automation sensors).

---

## Number

### Lua Environment Variables

Numeric variables shared across Lua scripts on the hub. Read and write from HA automations to pass setpoints or trigger conditions to hub-side logic.

```yaml
# Set a setpoint from HA
service: number.set_value
target:
  entity_id: number.sinum_setpoint_bedroom
data:
  value: 22.5
```

```lua
-- Read in a Sinum scene
local setpoint = variable[1]:getValue()
sbus[42]:setValue("target_temperature", setpoint * 10)
```

### SBUS Analog Output (0–10 V)

Direct voltage output control. HA range: `0`–`100` mapped to `0–10 V`.

---

## Update

Parent device firmware tracker. Each Sinum parent device (hardware module) appears as an `update` entity showing the installed firmware version. Updating firmware through this entity is not supported — use the Sinum web UI.

---

## Alarm Control Panel

Present only when the hub has an alarm system (`/api/v1/devices/alarm-system` returns data).

One entity per alarm zone.

- **Action**: arm away. The hub has one arm command and it takes only the PIN, so there are no home or night modes.
- **States**: `disarmed`, `arming` (exit delay running), `armed_away`, `pending` (entry delay running), `triggered` (violated, fire, emergency or flooding)
- **Code**: the numeric PIN of the alarm system is required to arm and to disarm; without it the call is refused before anything is sent.
- **Wrong PIN**: a virtual alarm system answers HTTP 200 and leaves the zone as it was. The panel compares the zone after the command with what was asked for and raises "The hub did not arm the alarm: check the PIN code" (or "disarm"). A Satel zone follows its panel and may lag behind the answer, so it is not judged this way.
- **Extra attributes**: `entry_delay_s`, `exit_delay_s`, `armed_mode` (when the hub reports it), input list formatted as `{class}/{id}`

---

## Camera

IP and ONVIF cameras (`ip_camera`, `onvif_camera`), NVR channels (`nvr_camera`) and intercoms (`intercom`) configured in Sinum are exposed as HA camera entities (the other parts of an intercom are not cameras, see below).

- **Snapshots**: fetched through the hub's proxy endpoint `/api/v1/devices/video/{id}/snapshot` (JPEG decoded from base64).
- **Live streaming**: enabled for `ip_camera` and `onvif_camera` types via `CameraEntityFeature.STREAM`. HA's internal stream proxy handles the RTSP connection — the URL is never sent to the browser. The individual device endpoint `/api/v1/devices/video/{id}` is queried for unmasked credentials at stream start. If the hub still masks the password, HA falls back to snapshot-only mode.
- **Status**: `is_on = True` when camera status is `"online"`.
- **Brand**: populated from hub `variant` field (e.g. `hikvision`); `generic` variants show no brand.
- **Extra attributes**: `video_type`, `ip`, `port`, `url_path`, `mac`, `status`, `purpose`, `room_id` — credentials are never exposed.
- **Availability**: follows `CoordinatorEntity.available` (coordinator `last_update_success`).

---

## Intercom and NVR — video bus

The video bus (`/api/v1/devices/video`) carries cameras and also the parts of an intercom and the channels of a recorder (NVR). Only cameras (`ip_camera`, `onvif_camera`, `nvr_camera`, `intercom`) become camera entities; relays and sensors of an intercom used to appear as cameras as well, which was wrong.

| Device type | Entities | Notes |
|---|---|---|
| `intercom` | camera, binary sensor **Call** | Call is on while the intercom holds a WebRTC offer (somebody is calling; about 30 s) |
| `relay` (intercom output) | `switch` | `PATCH state`; checked on a lab intercom |
| `two_state_input_sensor` | `binary_sensor` Input | |
| `motion_sensor` | `binary_sensor` Motion | PIR or radar |
| `light_sensor` | `sensor` illuminance (lx) | |
| `nvr_camera` (NVR channel) | camera, one `binary_sensor` per detection the channel reports (`supported_detections`: motion, person, vehicle, line crossing, intrusion, region enter/exit, tamper, alarm input, face, license plate), `sensor` Last detection (enum, with the age in seconds as an attribute), one `switch` per detection in `detections_enabled` | Detection switches use `enable_detection` / `disable_detection`; the recorder applies them in the background, so the switch follows `detections_enabled` once the recorder reports it |

The parts of an intercom are grouped under the intercom's device. NVR channel entities have **not** been checked against a real recorder (none on the lab boards); the intercom entities have. Not implemented yet: PTZ commands (`ptz_move`, `ptz_stop`, `ptz_preset`, `ptz_cruise`), `set_record_mode`, recorder status and info (`/parent-devices/video/{id}/nvr/status`, `/nvr/info`).

---

## EV Charger — OCPP

Charge points connected over OCPP (bus `ocpp`, device type `car_charger`) need firmware that exposes `/api/v1/devices/ocpp` (Sinum API 1.26). Older firmware answers 404 and no entities are created. Read and mapped against a real charge point (a Sinum Lite on 1.26.0-alpha.9 with one charge point and two connectors, 2026-12-10): every entity is built from that data without errors, and the auto charge switch was changed through Home Assistant and put back. The hub accepts `start_charge` and `stop_charge`; with no vehicle plugged in the connector stays `available`, so no charge started and the switch stayed off. A charge with a vehicle plugged in was not run on hardware.

| Entity | Platform | Source | Notes |
|---|---|---|---|
| Connector status | `sensor` (enum) | `connector_status` | available, preparing, charging, suspended_evse, suspended_ev, finishing, reserved, unavailable, faulted |
| Charge power | `sensor` | `charge_power` | mW → W |
| Vehicle battery | `sensor` | `soc` | % |
| Charger temperature | `sensor` (diagnostic) | `temperature` | ×0.1 °C |
| Energy charged: total, today | `sensor` | `energy_charged_total`, `energy_charged_today` | Wh, `total_increasing` |
| Phase 1–3 power, voltage, current | `sensor` (diagnostic) | `phase_N.active_power`, `.voltage`, `.current` | mW, mV, mA → W, V, A. Phase 1 is enabled by default; a phase the charger does not report gets no entity |
| Charging, Vehicle connected, Problem | `binary_sensor` | `connector_status` | Problem = `faulted` |
| Charging | `switch` | `connector_status`; commands `start_charge` / `stop_charge` | On while charging; no optimistic state, the hub answer and WebSocket events update it |
| Auto charge | `switch` (config) | charge point (parent) `auto_charge` | `PATCH /parent-devices/ocpp/{id}`; only when the charge point reports the setting. The charge point is looked up by class (`ocpp_parent_device`) and id, because `/parent-devices` lists the parents of every bus and an id is unique only within a class |

The charger device carries the charge point id as serial number and its software version; the charge point is its parent device.

---

## Custom device module

Devices of the custom device module (`/devices/custom-device-module`, written in Lua in the Sinum app) are read as their own bus, `custom_device_module`. They are not placed in rooms and have no parent device; each carries the id of its containing custom device and its module `uuid`. Their properties are the WTP ones, so they reuse the WTP entities, on their own store. Websocket events arrive with the class `custom_device_module`.

| Module type | Entity |
| --- | --- |
| `relay` | switch (PATCH `state`) |
| `dimmer` | light |
| `rgb_controller` | light with colour, white temperature, brightness and the controller's animations as effects (documented device commands) |
| `blind_controller` | cover with position and tilt (documented device commands) |
| `temperature_regulator` | climate; target temperature and `target_reached` binary sensor |
| `air_conditioner` | climate: on/off, mode (`automatic` = heat/cool, `cooling`, `heating`, `fan`, `drying`), target temperature, fan speed and vertical/horizontal swing, each offered only when the device lists choices. `eco` and `ion` have no Home Assistant counterpart: they are not offered, and the current mode stays readable in the `mode` attribute |
| `temperature_sensor`, `humidity_sensor`, `light_sensor`, `co2_sensor`, `pressure_sensor`, `iaq_sensor`, `aq_sensor` | sensors (plus battery and signal where reported; an air conditioner reports `battery: 0` and gets no battery sensor) |
| `two_state_input_sensor`, `motion_sensor`, `flood_sensor`, `smoke_sensor`, `opening_sensor` | binary sensors (a plain boolean per type) |
| `analog_output` | number |
| `analog_input` | sensor in the device's own unit and a diagnostic `value_valid` binary sensor |
| `radiator_actuator` | number for the valve opening within `opening_minimum`–`opening_maximum` (PATCH `opening`) |
| `common_valve` | switch for `enabled` (PATCH), `blockade` as an attribute |
| `button` | event entity (`pressed`, with the action and button count) and last-action sensor |
| `energy_meter` | total active power (W) and total energy (Wh) |
| `battery` | state of charge, charge power, energy charged and discharged today |
| `inverter` | PV power, power to the grid, energy produced |
| `car_charger` | charge power and energy charged |
| `water_meter`, `gas_meter`, `heat_meter` | volume and flow sensors; the heat meter adds flow and return temperature (its energy is read by the common description) |
| `heat_pump` | thermal demand (`none`, `heat`, `cool`), temperatures, `electric_heater_active` and a diagnostic `enabled` binary sensor. Read-only: no climate entity, because the API offers no documented write for it that was checked on hardware |
| `common_dhw_main` | temperatures and a `heat_demand` binary sensor, read-only for the same reason |

Units follow the API: power in mW, energy in Wh, volumes and flows in 0.01 m³ and 0.01 m³/h, temperatures in 0.1 °C; the sensors convert them. Writes were checked on a lab board for the air conditioner (`state`, `mode`, `fan_speed`, written together or alone) and the radiator actuator (`opening`); every value was restored afterwards.

Diagnostics list the devices under `cdm_devices`; values under credential-like keys are redacted at any depth.

## Device Availability

All Sinum entities use `available = bool(self._device)`. When the hub is unreachable and the coordinator falls back to cache, all entities remain available with stale state. If the cache is empty (fresh HA restart with hub down), entities show `unavailable`.

When a device is permanently removed from the hub, HA entities for that device are automatically removed from the entity registry on the next successful coordinator refresh. This prevents stale entries from accumulating. Parent devices (controllers and modules from the hub's parent device list) go the same way, with their connectivity, problem and update entities, once a refresh reads a non-empty list without them; a failed read removes nothing.

## Multi-Hub Device Names

When only one Sinum hub is configured, device names are shown as-is (e.g. `Energy Meter 1`). When two or more hubs are active, the hub name is automatically prepended to every device name (e.g. `tablica-wtp: Energy Meter 1`) to prevent collisions between identically-named devices on different hubs.

The prefix is added dynamically — it appears as soon as a second hub config entry is loaded and disappears if the count drops back to one (after an HA restart).
