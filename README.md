# Sinapse — Sinum Integration for Home Assistant

**Sinapse** connects a [TECH Sterowniki](https://www.techsterowniki.pl) **Sinum** building automation hub to Home Assistant over the local network. All physical and virtual devices are exposed as native HA entities with full read/write control and real-time state updates.

**Language:** English | [Polski](README.pl.md)

[![HACS](https://img.shields.io/badge/HACS-Custom-orange.svg)](https://hacs.xyz)
[![Home Assistant](https://img.shields.io/badge/Home%20Assistant-2024.12%2B-blue.svg)](https://www.home-assistant.io)
[![Tests](https://img.shields.io/badge/tests-2500%2B%20passing-brightgreen.svg)](tests/)
[![CC Gate](https://img.shields.io/badge/CC-≤4%20everywhere-brightgreen.svg)](tests/test_code_quality.py)
[![Version](https://img.shields.io/badge/version-0.10.2-blue.svg)](custom_components/sinum/manifest.json)
[![License](https://img.shields.io/badge/license-Source%20Available-lightgrey.svg)](LICENSE)

---

## What You Get

- **Real hubs, real Home Assistant**: six lab hubs on firmware 1.24 (July 2026); on 2026-12-09 three of them again on firmware 1.26.0-alpha.7 to alpha.10 with a real Home Assistant core (about 2 500 Sinum entities)
- **15 entity platforms**: climate, sensor, binary\_sensor, switch, cover, light, event, button, number, select, fan, notify, update, alarm\_control\_panel, camera
- **9 local surfaces**: Virtual, WTP, SBUS, LoRa, SLINK, Modbus, Video, OCPP, custom device module — polled in parallel every 30 s
- **Real-time push** via WebSocket (\< 1 s latency), MQTT bridge as fallback
- **2 400+ passing tests** across 60+ test files (plus an opt-in live suite against a real hub), 100% line coverage, CC ≤ 4 on every function, ruff and mypy clean

---

## Quick Start

```
1. HACS → Integrations → ⋮ → Custom repositories
   URL: https://github.com/zaba848/sinapse-sinum-integration-for-home-assistant
   Category: Integration

2. Install "Sinum (Sinapse)" → Restart Home Assistant

3. Settings → Devices & Services → Add Integration → search "Sinum"
   Enter hub IP and API token

4. WebSocket real-time transport is enabled by default.
```

→ **[Full Installation Guide with screenshots](docs/installation.md)**

---

## Documentation

| Document | Contents |
|---|---|
| [Installation Guide](docs/installation.md) | HACS, manual install, token setup, step-by-step screenshots |
| [Entity Reference](docs/entities.md) | All platforms, attributes, automation examples |
| [Real-Time Transports](docs/real-time.md) | WebSocket setup + MQTT bridge (legacy) |
| [Home Assistant bridge](docs/bridge.md) | Custom device the integration installs on the hub: notifications, hub events, your own Lua functions |
| [Development Guide](docs/development.md) | Setup, tests, CC rules, adding new device types |
| [CHANGELOG](CHANGELOG.md) | Full version history |
| [Security Policy](SECURITY.md) | Vulnerability reporting |
| [Contributing](CONTRIBUTING.md) | How to contribute, code style, PR checklist |

---

## Architecture

```
Sinum Hub
    │  REST API (HTTP/JSON)  PATCH /api/v1/devices/{bus}/{id}
    ▼
SinumClient (api.py)
    │  aiohttp · JWT auto-refresh · 408 retry · SinumNotSupportedError on 404
    ▼
SinumCoordinator (coordinator.py)
    │  DataUpdateCoordinator · parallel bus fetch · cached fallback
    │  removed_ids tracking → stale entity registry cleanup
    │
    ├──► Entity platforms (climate · sensor · switch · cover · light · …)
    │    Read: coordinator.{bus}_devices[id]
    │    Write: coordinator.client.patch_{bus}_device(id, payload)
    │
    ├──► WebSocket bridge (websocket.py)     ← recommended real-time
    │    Hub pushes device_state_changed events
    │    Coordinator cache patched immediately → entities refresh < 1 s
    │
    └──► MQTT bridge (mqtt.py + lua_scripts/mqtt_bridge.lua)  ← legacy fallback
         Hub Lua script publishes state changes to MQTT broker
         Integration subscribes and patches coordinator cache
```

**Auth**: prefers static API token (no expiry). Falls back to username + password with JWT auto-refresh on 401.

**Error handling**: `SinumConnectionError` on network/JSON failures. Coordinator returns cached state during hub outages. Write operations surface errors as `HomeAssistantError` in the HA UI. HTTP 408 (bus busy) retried once after 1 s.

---

## Supported Devices

### Entity Platforms

| Platform | Description |
|---|---|
| `climate` | Virtual thermostats · WTP/SBUS fan coils · temperature regulators · heat pump manager · air conditioners (custom device module) |
| `sensor` | Temperature · humidity · CO₂ · pressure · illuminance · PM · IAQ · power · energy · voltage · current · weather · hub diagnostics · Energy Center · automation status · schedule summaries · EV charger values (OCPP) · intercom light sensor · custom device module meters, batteries, inverters and heat pump values |
| `binary_sensor` | Flood · motion · opening · smoke · two-state input · WTP fan coil valve state · parent device connectivity · EV charging state · intercom inputs, motion and call · NVR detections |
| `switch` | Virtual relay integrators · WTP/SBUS relays · wicket (electric strike) · valve\_pump · common\_valve · EV charging and auto charge · intercom relay · NVR detection switches |
| `cover` | Virtual blind integrators · gate · WTP/SBUS blind controllers |
| `light` | Virtual dimmer/RGB integrators · WTP/SBUS dimmers · WTP/SBUS RGB controllers |
| `event` | Physical button press events — fires per press, ideal for HA automations (buses and custom device module) · **Hub event** of the Home Assistant bridge (events sent by hub scripts) |
| `button` | Sinum Lua scenes (activated via `POST /activate`) · **Restart hub** on the hub device (disabled by default) |
| `number` | Numeric Lua environment variables · SBUS analog output (0–10 V) · radiator valve opening (custom device module) |
| `update` | Parent device firmware tracker |
| `alarm_control_panel` | Alarm system (when present on hub) |
| `camera` | IP/ONVIF cameras · NVR channels · intercoms — RTSP stills (when credentials available) + hub snapshot fallback + WebRTC live view |

### Device Types per Bus

**Virtual** — `thermostat` · `relay_integrator` · `blind_controller_integrator` · `gate` · `wicket` · `dimmer_rgb_controller_integrator` · `dimmer_rgb_integrator` · `heat_pump_manager`

**WTP bus** — `temperature_sensor` · `humidity_sensor` · `pressure_sensor` · `light_sensor` · `co2_sensor` · `iaq_sensor` · `aq_sensor` · `motion_sensor` · `flood_sensor` · `opening_sensor` · `smoke_sensor` · `two_state_input_sensor` · `relay` · `dimmer` · `rgb_controller` · `blind_controller` · `energy_meter` · `fan_coil` · `fan_coil_v2` · `temperature_regulator` · `button`

**SBUS bus** — `temperature_sensor` · `humidity_sensor` · `light_sensor` · `motion_sensor` · `two_state_input_sensor` · `analog_input` · `analog_output` · `impulse_meter` · `relay` · `dimmer` · `rgb_controller` · `fan_coil` · `temperature_regulator` · `button` · `valve_pump` · `common_valve` · `pulse_width_modulation` · `blind_controller` · `energy_meter`

**LoRa bus** — `temperature_sensor` · `humidity_sensor` · `opening_sensor` · `flood_sensor` · `relay` · `two_state_input_sensor` · `smoke_sensor`

**OCPP bus** (API 1.26, firmware with `/devices/ocpp`) — `car_charger`; the charge point is its parent device

**Custom device module** (API 1.26, `/devices/custom-device-module`; not placed in rooms, see the [Entity Reference](docs/entities.md#custom-device-module)) — `relay` · `dimmer` · `rgb_controller` · `blind_controller` · `temperature_regulator` · `air_conditioner` · `radiator_actuator` · `common_valve` · `analog_input` · `analog_output` · `button` · `temperature_sensor` · `humidity_sensor` · `light_sensor` · `co2_sensor` · `pressure_sensor` · `iaq_sensor` · `aq_sensor` · `two_state_input_sensor` · `motion_sensor` · `flood_sensor` · `smoke_sensor` · `opening_sensor` · `energy_meter` · `battery` · `inverter` · `car_charger` · `water_meter` · `gas_meter` · `heat_meter` · `heat_pump` · `common_dhw_main`

**Video bus** — `ip_camera` · `onvif_camera` · `nvr_camera` · `intercom`, and the parts of an intercom: `relay` · `two_state_input_sensor` · `motion_sensor` · `light_sensor`

---

## Configuration Reference

### Integration options (Settings → … → Sinum → Configure)

| Option | Default | Description |
|---|---|---|
| Scan interval | 30 s | REST poll interval (10–300 s). Always active as safety reconciliation path. |
| Enable WebSocket real-time transport | **on** | Persistent WS to hub for instant state push (<1s latency). Enabled by default in v0.6.0+. |
| WebSocket endpoint path | `/api/v1/ws` | Change only if your hub firmware uses a non-standard path. |
| Enable MQTT real-time transport | off | Legacy MQTT push via Lua bridge. Use only if WS is not supported. |
| MQTT topic prefix | `sinum` | Must match `TOPIC_PREFIX` in `mqtt_bridge.lua`. |
| Install the Home Assistant bridge on the hub | **on** | Installs and keeps up to date one custom device on the hub, the [Home Assistant bridge](docs/bridge.md), which carries notifications, hub events and calls of your Lua functions. Turning the option off leaves an installed bridge on the hub; `sinum.remove_bridge` deletes it. |

### Re-authentication

If the hub token or password changes, HA shows a persistent notification. Click **Re-authenticate** and enter the new credentials — no restart needed.

### Multiple hubs

Multiple Sinum hubs can be added as separate config entries. All Sinum services (`sinum.send_notification`, `sinum.update_schedule`, `sinum.upload_mqtt_bridge`, `sinum.run_scene`, `sinum.reboot_hub`, `sinum.call_hub_function`, `sinum.install_bridge`, `sinum.remove_bridge`) accept an optional `entry_id` field to target a specific hub. With more than one hub loaded, every service except `sinum.send_notification` requires it. Without `entry_id`, `sinum.send_notification` goes out through every loaded hub; the user IDs in `users` belong to one hub, so set `entry_id` when you use `users` with several hubs.

When two or more hubs are active, device names automatically gain a hub-name prefix (e.g. `tablica-wtp: Energy Meter 1`) to prevent collisions. Single-hub installations show clean names without a prefix.

---

## HA Services

### `sinum.send_notification`

Sends a push notification via the hub to the Sinum mobile app. It goes through the [Home Assistant bridge](docs/bridge.md) that the integration installs on the hub; `level` (`info`, `warning`, `error`) and `users` (Sinum user IDs) are optional.

```yaml
service: sinum.send_notification
data:
  title: "Home Assistant"
  message: "Front door open for 10 minutes."
  level: warning
```

### `sinum.update_schedule`

Updates a Sinum thermal schedule. Useful for dynamic heating programs from HA automations.

```yaml
service: sinum.update_schedule
data:
  schedule_id: 3
  payload:
    name: "Summer Mode"
    periods:
      - start: "08:00"
        temperature: 210   # °C × 10
```

### `sinum.upload_mqtt_bridge`

Renders and uploads the Lua MQTT bridge script to a hub scene. Replaces manual copy/paste.

```yaml
service: sinum.upload_mqtt_bridge
data:
  scene_id: 1         # scene ID on the hub to overwrite
  mqtt_client_id: 1   # MQTT client ID from Sinum web UI
  dry_run: false      # set true to preview Lua without uploading
```

### `sinum.call_hub_function`

Runs a function of the `ha_functions` Lua extension of the [Home Assistant bridge](docs/bridge.md) on the hub (administrators only). The result shows in the bridge **Status** sensor. Also: `sinum.install_bridge` and `sinum.remove_bridge`.

```yaml
service: sinum.call_hub_function
data:
  function: ping
  argument: "from Home Assistant"
```

### `sinum.reboot_hub`

Restarts the hub (`POST /system/reboot`). The hub is unreachable for about a minute and heating control pauses meanwhile; the integration reconnects by itself. Only administrators can call it. The same action is available as the **Restart hub** button on the hub device, which is disabled by default (enable it in the entity settings). The button has no administrator check: once it is enabled, anyone who can press buttons in Home Assistant can restart the hub.

```yaml
service: sinum.reboot_hub
data:
  entry_id: "<config entry id>"   # only needed with more than one hub
```

---

## Tested Hubs

| Hub | Firmware | Virtual | WTP | SBUS | LoRa | SLINK | Modbus | Video | Alarm | Custom module |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| tablica-wtp | 1.26.0-alpha.9 | 52 | 262 | 8 | 0 | 2 | 1 | 0 | 1 | 37 |
| sinum-tablica-sbus2 | 1.26.0-alpha.7 | 54 | 54 | 213 | 0 | 5 | 0 | 8 | 16 | 6 |
| tablicaKlimak | 1.26.0-alpha.10 | 30 | 59 | 38 | 0 | 0 | 0 | 0 | 0 | 64 |
| sinum-tablica-sbus-1 | 1.24.0-alpha.4 (2026-07, not re-tested) | 171 | 35 | 436 | 0 | 0 | 1 | 0 | 3 | n/a |
| tablica-video-nowa | 1.24.0-alpha.4 (2026-07, not re-tested) | 6 | 21 | 77 | 0 | 0 | 1 | 6 | 0 | n/a |
| sinum-lora | 1.24.0-alpha.4 (2026-07, not re-tested) | 0 | 0 | 0 | 2 | 0 | 0 | 0 | 0 | n/a |

2026-12-09, the first three rows (counts are devices on the hub): read-only smoke checks, and live end-to-end checks with a real Home Assistant core (2026.6.4, the version of the test Raspberry Pi; also run on the CI-pinned 2026.2.3) that call Home Assistant services, read the hub back over the raw API and restore the state. Home Assistant loads 1 270, 812 and 448 Sinum entities from these three hubs (in table order) without warnings. Checked on hardware: blinds (position, stop, tilt, opening/closing state), dimmers, relays, a virtual relay integrator, a virtual RGB integrator, WTP and SBUS RGB controllers, a gate, climate (virtual thermostat, heat pump manager, SBUS and WTP regulators), SBUS fan coil gear, intercom relay and sensors, WebSocket real-time updates. The 1.24 rows passed the read-only smoke, API coverage, HIL smoke and WebSocket checks on 2026-07-01 and were not repeated. On 2026-12-10 the custom device module was added (37, 6 and 64 devices on the first, second and third board; `n/a` = firmware without that bus, not read). On the test Raspberry Pi it gives 86 entities from the first two boards, none unavailable; writes were checked on an air conditioner and a radiator actuator of the third board and restored afterwards.

**OCPP on hardware:** a Sinum Lite (1.26.0-alpha.9) with one charge point and two connectors was read, every OCPP entity (42 of them) is built from that data without errors, and the auto charge switch was changed through Home Assistant and put back, and the start and stop commands were accepted (no vehicle was plugged in, so no charge started); the other lab hubs answer 404 on `/devices/ocpp`. **Alarm on hardware:** a throw-away virtual alarm system with its own PIN, created and deleted by the test, was armed and disarmed through the Home Assistant alarm panel (exit delay, wrong PIN, no PIN). **Not checked on hardware:** a charge with a vehicle plugged in, NVR channels, and the custom device module's buttons and common valves (no lab hub has them; built from the API specification).

`tablica-wtp` (WTP-heavy): 108 WTP relays, 17 blind controllers, 15 temperature regulators, 28 buttons, full sensor suite (temperature/humidity/CO₂/IAQ/pressure/light/motion/flood), 2 fan coils, 1 energy meter. Its blinds accept commands but the hub resets the target after about 4 s without movement (test rig); the SBUS blinds on `sinum-tablica-sbus2` move.

`sinum-tablica-sbus-1` (SBUS-heavy): 83 virtual thermostats, 51 SBUS temperature regulators, 69 SBUS relays, 38 SBUS dimmers, 6 SBUS RGB controllers, 30 SBUS buttons, 134 SBUS temperature sensors, 46 SBUS humidity sensors, 1 heat pump manager.

`sinum-lora` (LoRa gateway): 2 LoRa devices from Atim ACW THO sensor (EUI 70B3D59BA000A200) — temperature and humidity, battery level, signal strength. EUI shown as serial number in HA device registry.

---

## Quality Assurance & Testing

### Local Quality Gates (Required before every merge)

```bash
# All tests pass (no regressions)
python3 -m pytest -q

# Cyclomatic Complexity ≤ 4 everywhere
python3 -m pytest -q tests/test_code_quality.py

# Ruff style checks
ruff check custom_components/

# No uncommitted formatting issues
ruff format --check custom_components/

# Type safety
mypy custom_components/sinum/ \
  --ignore-missing-imports --no-site-packages

# No credentials in staged commits
git diff --cached | grep -iE "password|token|api.?key|secret" || echo "✓ Safe to commit"
```

### Post-Release Hardware Testing (lab hubs)

The three checks below take their credentials from the environment; set them there first (for example from a git-ignored `.env` file).

```bash
# Read-only smoke check. Every hub needs credentials, or it fails: a token from
# SINUM_<LABEL>_TOKEN (e.g. SINUM_HUB1_TOKEN) or SINUM_API_TOKEN, else a password login with
# SINUM_<LABEL>_PASSWORD or SINUM_PASSWORD (user SINUM_<LABEL>_USERNAME or SINUM_USERNAME, default admin).
# Rewrites docs/hardware_smoke_latest.md: check the diff before you commit.
export SINUM_SMOKE_HUBS="HUB1=http://<hub-ip-1>,HUB2=http://<hub-ip-2>"
python3 scripts/hardware_smoke_check.py

# Write validation on one hub (writes and restores, see below; use a test hub).
# Logs in as admin with the password in SINUM_PASSWORD; it does not take a token.
export SINUM_HOST="<hub-ip>"
python3 scripts/validate_api_writes.py

# WebSocket check: waits up to 30 s for device_state_changed events (stops after 5),
# checks their format and fails when none arrives. Host without http://.
python3 tests/hardware_in_loop/hil_websocket.py --host <hub-ip> --token "$SINUM_API_TOKEN" --timeout 30
```

`validate_api_writes.py` changes each value, reads it back and writes the original back: the state of up to two LoRa relays, the target level of up to two SBUS dimmers, the work mode (heating, cooling, automatic) and the `enabled` flag of the first heat pump manager, and the first schedule's `fallback.target_temperature` (+10, that is 1 °C; skipped when the schedule has no such field). The alarm part runs only when `SINUM_ALARM_TEST_PIN` is set and not every zone is armed: it arms the first disarmed zone with that PIN and disarms it again. A request that fails midway can leave a value changed, so read the errors in the report, `docs/live_write_validation_latest.md` (it contains the hub address; do not commit it).

Live end-to-end suite (opt-in, **writes to the hub and restores it**; use a test hub). It runs a real Home Assistant core, calls Home Assistant services and reads the hub back over the raw API, because a PATCH with an unknown key is a silent no-op (HTTP 304). Without `SINUM_HIL_HOST` and `SINUM_HIL_TOKEN` every test is skipped; each scenario also needs the id of a device it may operate (see the header of the file):

```bash
export SINUM_HIL_HOST="<hub-ip>"
export SINUM_HIL_TOKEN="<api-token>"
export SINUM_HIL_SBUS_BLIND=<id> SINUM_HIL_SBUS_DIMMER=<id> SINUM_HIL_SBUS_RELAY=<id>
python3 -m pytest tests/hardware_in_loop/test_ha_end_to_end.py -s
```

### Test Coverage

| Metric | Value | Target |
|---|---|---|
| Test files | 90+ | ≥40 |
| Test cases | 2600+ | ≥1600 |
| Ruff violations | 0 | 0 |
| MyPy errors | 0 | 0 |
| CC > 4 functions | 0 | 0 |
| Buses in the shared fixture file | 6 of 9 (custom device module, OCPP and video devices have fixtures in their own tests) | — |
| Hardware inventory | 3 of 6 hubs re-tested on firmware 1.26 (2026-12-09) | 3/3 PASS |

---

## Known Limitations

| Limitation | Details |
|---|---|
| **SBUS button action type without push transport** | SBUS hub resets `action` to `""` immediately after a press. Press IS detected via `buttons_count`, but `action` will be `None` without WebSocket/MQTT. |
| **`custom_device` virtual type** | Lua contracts vary per installation — not mapped to HA entities, except the [Home Assistant bridge](docs/bridge.md) the integration installs itself (**Status** sensor, **Hub event**). Use scenes/automations instead. |
| **`thermostat_output_group`** | Diagnostic sensor (output count) only, no direct control entities. |
| **Virtual blind integrators** | Report `position = None` when no physical controllers are linked (hub configuration issue, not integration bug). |
| **Energy Center** | Sensors appear only when hub firmware exposes `/api/v1/energy-center/*`. |
| **Schedules** | Read-only sensors + `sinum.update_schedule` service. Full schedule editing UI is not implemented. |
| **LoRa sensors** | Temperature, humidity, opening, flood, smoke and two-state-input entities are verified on hardware (ACW THO sensor). EUI is exposed as the device serial number and `software_version` as firmware in the HA device registry. LoRa relay write support is implemented but not yet validated on hardware. |
| **SLINK / Video** | Require specific hardware modules. SLINK relay and energy meter entities are mapped; video cameras use RTSP (when credentials are available) for thumbnail stills and WebRTC for live view, with hub snapshot as fallback. The parts of an intercom (relay, inputs, motion and light sensor) have their own entities and are not cameras. |
| **OCPP chargers, NVR channels** | OCPP: read on a charger (Sinum Lite 1.26.0-alpha.9) and the auto charge switch written and restored; the start and stop commands are accepted, a charge with a vehicle plugged in was not run. NVR channels follow the API documentation and have not been checked against a recorder. The other lab hubs (firmware 1.26.0-alpha.7 to alpha.10) have no `/devices/ocpp`; firmware without the endpoint simply creates no charger entities. PTZ and recording mode of an NVR are not implemented yet. |
| **Alpha firmware 408s** | Intermittent on bus polling. Integration retries once then serves cached state. |

---

## Security Best Practices

The hub communicates over plain HTTP on the local network.

- **Network**: place the hub on a dedicated IoT VLAN. Allow only HA to reach it on port 80. Block direct internet access.
- **Token over password**: generate a dedicated API token for HA integration. It is scoped, doesn't grant shell access, and can be revoked independently.
- **Never expose**: do not paste the token into GitHub issues, logs, screenshots, or chat messages. The integration redacts it from HA diagnostics.
- **TLS (optional)**: place an nginx or Caddy reverse proxy on the VLAN that terminates TLS and forwards to the hub.
- **Reauth protection**: integration blocks re-authentication after 5 consecutive failures for 5 minutes.

See also: [SECURITY.md](SECURITY.md)

---

## Official Sinum Resources

| Resource | URL |
|---|---|
| Sinum REST API docs | <https://apidocs.sinum.tech/> |
| Lua scripting manual | <https://www.techsterowniki.pl/!uploads/SINUM/LUA_user_manual.pdf> |
| Sinum FAQ (PL) | <https://www.techsterowniki.pl/blog/system-sinum-najczesciej-zadawane-pytania> |
| Knowledge base (PL) | <https://www.techsterowniki.pl/blog/kategoria/sinum> |
| Google Home integration | <https://www.techsterowniki.pl/blog/polaczenie-centrali-sinum-z-usluga-google-home> |
| Sinum Cloud app | <https://sinum.tech/sign-in> |

---

## Legal Notice

This is an unofficial community project. Not affiliated with, authorized by, or maintained by TECH Sterowniki. "TECH", "Sinum" and related names may be trademarks of their respective owners. This integration uses the hub's documented local API to control devices in the user's own installation. Users are responsible for compliance with local law and vendor terms.

---

## License

**Source Available — Commercial Use Restricted**

© 2026 Tomasz Panek · All Rights Reserved

Personal and non-commercial home automation use: **free**.  
Business, organizational, or product deployment: **license required** — contact zaba9214@gmail.com.

See [LICENSE](LICENSE) for full terms.
