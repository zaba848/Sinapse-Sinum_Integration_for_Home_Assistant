# Sinapse — Maintenance & Release Plan

**Current release:** 0.8.4  
**Last updated:** 2026-12-10 (write-path audit progress)

---

## Roadmap after the 2026-12-09 session

Released as 0.8.3 on 2026-12-09 (CHANGELOG): blinds, gates and wickets through the documented command endpoint; fan coil gear and virtual RGB integrator writes; gate state; fail-fast start with an unreachable hub (Raspberry Pi start 257 s → 65 s); MQTT bridge v0.8.3; **OCPP chargers**; **intercom parts and NVR channel entities** (and only real cameras as cameras).

### Next, in order

| # | Item | Why now | Needs |
|---|---|---|---|
| 1 | ~~Release v0.8.3~~ | **Done 2026-12-09** (version bump through a PR because the ruleset blocks pushes to `main`, then the tag) | |
| 1b | ~~Release v0.8.4~~ | **Done 2026-12-10** (write-path audit fixes; owner prefers more, smaller releases) | |
| 2 | **Hardware checks** | OCPP chargers and NVR channels follow the documentation only; the writes (commands, `auto_charge` PATCH, `enable_detection`) are exactly the kind that fail silently | A board with firmware that has `/devices/ocpp` (lab boards answer 404 on alpha.7 to alpha.10) and a charger; an NVR; repoint the Raspberry Pi's six Sinum entries (they hold old addresses, so nothing is verified on the Pi itself) |
| 3 | **Finish the write-path audit** | The live harness found three bugs of one class in a day | **Done 2026-12-10, checked on hardware:** heat pump manager (target temperature written to the mode's own key; `enabled`, `work_mode` and the DHW switch confirmed), WTP and SBUS RGB controllers (documented commands instead of the Lua scene / PATCH of `color`), `fan.turn_on` (always raised `TypeError`), WTP fan coil V2 turn-on mode (`automatic` is HTTP 422), bus dimmer brightness 1. **Checked against the spec only (no such device on the lab boards):** SBUS valve `enabled`, PWM `duty_cycle`, analog output `value`, selects, scene activation. **Still open:** alarm `arm` / `disarm` (the API hides the PIN, so a lab run needs one from the owner) and the `mode` key that ARM_HOME / ARM_NIGHT add to `arm` (API 1.26.0: `arm` takes only the PIN; Satel zones have `arm_in_mode` with an integer mode 0 to 3), the button backlight light (`color` only recolours the widget; the real backlight is `backlight_*` on WTP / SBUS relays and dimmers), the notify entity (the endpoint it posts to is 404 on firmware alpha.9 and absent from the spec); read side of the sensors. RGB controllers also report `animations` / `active_animation` (effects), which no entity exposes yet |
| 4 | **NVR follow-ups** | PTZ is the main reason to own an NVR camera | `ptz_move`, `ptz_stop`, `ptz_preset`, `ptz_cruise` as entity services on NVR cameras; `set_record_mode`; `/parent-devices/video/{id}/nvr/status` and `/nvr/info` (capabilities decide whether PTZ is offered) |
| 5 | **`custom_device_module` bus** | Largest functional gap: Lua custom devices (relay → switch, dimmer/RGB → light, sensors, meters, heat pump, air conditioner, blind controller) are not exposed at all; the lab has online dimmers and relays on `tablica-wtp` and two blind modules on `TablicaKlimakonwektory` | `BusSpec` + `/devices/custom-device-module`; reuse the existing entity classes through the registry |
| 6 | **`weather` entity** | Only sensors exist today; the hub's `/weather` is already wrapped | Check the payload (scale, forecast fields) on a board; hourly and daily forecast |
| 7 | **Energy Center for the Energy dashboard** | PV, grid, building and battery power are attributes of one sensor | Separate power sensors, consumption/production "today" counters, `available: false` → unknown |
| 8 | **New buses `tech` (TECH RS), `smesh`, `system_module`** | Listed in P1; the API docs now confirm the REST shape | Spike on a board that has such devices; TECH RS type names changed (see the Lua delta above) |
| 9 | **Small ones** | Cheap, visible | Area follows a room move in Sinum; `set_virtual_temperature`-style service (needs write testing); hide tilt on `roller_shade` blinds; `via_device` that points at a parent that is not registered yet (Home Assistant warns it will stop working); README tested-hubs table is still firmware 1.24.x |
| 10 | **CI hygiene** | Red for months, hides real failures | HACS Validation fails on the LICENSE not being recognised (owner decision: standard licence text, or ignore the check); the quality-dashboard bot cannot push to `main` since 2026-10-19 (write to the step summary instead); Hardware Nightly has no runner; Dependabot PRs #34 and #35 |

Ideas taken from the analysis of a cloud-based third-party integration (clean-room only: its licence forbids copying code, ideas and API facts are free): items 5, 6, 7 and the area-follows-room item above. Not worth doing: a cloud mode (needs the user's account password and an app credential), an HA → Sinum bridge of 2,500 lines, the cloud-only maintenance sensor.

### API 1.26.0 coverage (spec against code, name based, rough)

Buses the integration fetches: `virtual`, `wtp`, `sbus`, `lora`, `slink`, `modbus`, `video`, `ocpp` (new), alarm. **Not fetched at all:** `tech`, `smesh`, `custom_device_module`, `system_module`. The WebSocket events document lists these device classes: wtp, tech, virtual, system_module, sbus, slink, smesh, ocpp, lora, modbus, alarm_system, custom_device_module, video.

Types in the spec that no code mentions, on buses we do fetch:

| Bus | Types |
|---|---|
| WTP | `fan_control`, `ir_heater`, `radiator_actuator`, `throttle` |
| SBUS | `air_conditioner`, `buffer`, `heat_meter`, `irrigation_circuit`, `m_bus_meter` (`mbus_meter`), `mpec_valve`, `switching_valve`, `valve_analog_pid`, `water_meter`, `wind_sensor` |
| Virtual | `custom_device` |
| Video | NVR recorder status and PTZ (commands exist in the spec) |

Modbus is handled by generic device types (`inverter`, `heat_pump`, ...); the spec lists vendor schemas (56) for the same generic types, so they are not gaps. Per bus, the types of the four unsupported buses are all gaps (TECH RS: pellet boiler, solar, ventilation, heat buffer, additional pumps; SMesh: CO, gas, moisture, signal repeater; system modules: extenders, transceivers, LoRa gateway, IR/RF remotes).

New in the API and now handled: **OCPP** (`/devices/ocpp`, `/parent-devices/ocpp`: connector status, power, voltage, current, energy, state of charge, `start_charge` / `stop_charge`, `auto_charge`); **video bus** intercom parts and NVR channel detections.

---

## Maintenance Cycles (completed in 0.8.1)

| Cycle | Scope | Status |
|---|---|---|
| 0 | `_bus_registry.py` — central bus routing | Done |
| 1 | `services.py` extraction from `__init__.py` | Done |
| 2 | Coordinator fetch driven by `BUS_REGISTRY` | Done |
| 3 | Lifecycle multi-hub tests + reconfigure WS path | Done |
| 4 | Coverage gates extended (websocket, lifecycle, sensor_modbus, services) | Done |
| 5 | `patch_wtp_device`/`patch_sbus_device` dispatch + store-lookup consolidation (`_bus_registry.bus_patch_method`/`bus_store`) across climate/fan/select/light/event/sensor_bus | Done — 0.8.2 |

## Shipped in 0.8.2

- Cycle 5 above (dispatch/store-lookup consolidation)
- Performance metrics in `diagnostics.py`: request/retry/coalescing counters, coordinator update latency, WS reconnect counters — closes the "Performance metrics / observability" backlog item below

---

## Release checklist

1. Full pytest suite + 100% coverage
2. `scripts/validate_coverage_gates.py`
3. `scripts/check_release_gate.py`
4. Hardware smoke (`scripts/hardware_smoke_check.py`)
5. Tag + GitHub Release + HACS visibility
6. Deploy to HA RPi (`scripts/deploy_rpi.sh`)

---

## v0.9.0 backlog (not blocking 0.8.1)

| Item | Status |
|---|---|
| P5.2 Camera motion events | **Done** (`event.py`, `websocket.py::_handle_motion_detected`) — verified in code + `test_event.py`; still needs a live re-check once VIDEO hub is back online |
| P5.3 SBUS blind position feedback | **Done** — live via generic `_bus_registry` WS/MQTT routing into `sbus_devices`, not just REST poll; verified in `cover_sbus.py` + `test_cover_extended.py` |
| LoRa relay PATCH live validation | Blocked — no relay hardware |
| Schedule editing UI | Not planned — `update_schedule` service + read-only sensors already cover this; a dedicated UI isn't idiomatic HA (service calls are the standard pattern) unless a concrete user ask surfaces |
| Performance metrics / observability | **Done — 0.8.2** — `diagnostics.py` now includes `last_update_duration_ms`, `last_update_success_time`, `fetch_failure_count`, HTTP request/retry/coalescing counters, and WS `ws_connect_count`/`ws_reconnect_count`; verified live on `sinum-tablica-sbus-1` |

---

## Lua API Manual v1.26.0 (rev. 2026-09-28) — gap analysis & plan

Previous reference: public `LUA_user_manual.pdf` rev. 2025-04-01 (667 pp). New: v1.26.0, 1298 pp.
Local copy (gitignored, internal source): `docs/reference/LUA_user_manual.{pdf,txt}`.

### P0 — bugs found against the new manual (small, ship in 0.8.3)

**Status 2026-12-09:** #1–#5 committed; blind behaviour checked live on firmware 1.26.0-alpha.7 and alpha.9 (see P0b). Pending: bridge re-upload to the hubs (manual: `sinum.upload_mqtt_bridge`).

| # | Item | Where | Tests |
|---|---|---|---|
| 1 | WTP blind: `configuration_completed=false` → hub silently ignores open/close. Surface it: entity `available=False` (or raise `HomeAssistantError` with a "calibrate first" message) + expose as diagnostic attribute | `cover_wtp.py`, `mqtt_bridge.lua` `OPTIONAL_FIELDS` | uncalibrated → unavailable/error; field absent (old fw) → unchanged behaviour |
| 2 | Blind `percent_opening_control` label: without it the hub clamps target to 0/50/100 %. Snap `set_cover_position` to nearest allowed step (or drop `SET_POSITION`) when label missing | `_cover_helpers.py` (shared helper), `cover_wtp.py`, `cover_sbus.py` | label present/absent/labels missing |
| 3 | WTP blind tilt: manual documents `target_tilt`/`current_tilt` (label `percent_tilt_control`) for WTP too — `cover_wtp.py` is position-only. Reuse `_sbus_blind_features` logic (move to `_cover_helpers`) instead of duplicating | `cover_wtp.py`, `cover_sbus.py`, `_cover_helpers.py` | WTP with/without tilt; bridge publishes `current_tilt`/`target_tilt` |
| 4 | `mqtt_bridge.lua::find_device()` looks up by `id` across all containers and ignores `event.source.type` — IDs overlap between buses (wtp[5] ≠ sbus[5]), so a change on one bus can publish the other bus's device under the wrong `source`. Use `event.source.type` → container map | `lua_scripts/mqtt_bridge.lua` | Lua render test + HA-side test for overlapping IDs |
| 5 | `floor.level` removed from API — `sinapse_api.lua` reads it inside `pcall`, so every floor entry fails and `/sinapse/floors` returns `[]` on new firmware. Read via safe getter, sort by `id` fallback | `lua_scripts/sinapse_api.lua` | (endpoint not consumed by HA yet — low impact) |

Complexity guard: items 1–3 must go through `_cover_helpers.py` so `cover_wtp`/`cover_sbus` stay thin (no new branches duplicated per bus; keep radon CC ≤ B).

### P0b — device commands use the documented endpoint (found 2026-12-09)

Hardware check (firmware 1.26.0-alpha.7 and alpha.9, API 1.4; a WTP blind, an SBUS blind, a virtual blind integrator): the hub answers the legacy `PATCH {"command": "open", "opening_percentage": N}` with HTTP 304 and does nothing, while the documented `POST /devices/<bus>/<id>/command/<command>` (`up`, `down`, `stop`, `open {open}`, `tilt {tilt}`) returns 200 and moves the blind. The client counted 304 as success, so blinds failed silently. `stop` on an idle blind also returns 304 (nothing to do), so 304 stays accepted on the command endpoint. A no-op `down` / `open` to the current position returns 200.

Done: `SinumClient.command_device` (404 → legacy PATCH fallback for older firmware); blinds (WTP/SBUS/virtual), gates and wickets use it; motion detection works without `action_in_progress`; tilt follows `percent_tilt_control`; the protocol contract tests pin the documented form.

Also found the same way (2026-12-09, live): the fan coil gear was sent as the dotted key `fan.manual_fan_gear` (ignored, HTTP 304; now the nested `{"fan": {"manual_fan_gear": ...}}`), and virtual RGB integrators PATCHed the read-only `led_color` / `white_temperature` (now `set_color` / `set_temperature` / `set_brightness` commands).

Verified end to end (real Home Assistant core 2026.6.4 + this integration + lab boards, hub read back over the raw API): blinds (position, stop, tilt, closing), dimmers, relays, a virtual relay integrator, a virtual RGB integrator, a gate, climate (virtual thermostat, SBUS and WTP regulators: temperature and mode), fan coil gear, WebSocket real-time updates.

Still open — check against the 1.26.0 spec and, where a write is possible, on a lab board: heat pump manager (`enabled`, `work_mode`), DHW switch, SBUS common valve (`enabled`; the spec only lists TECH common valves), PWM / analog output numbers (`duty_cycle`, `value`), selects (`work_mode`), WTP RGB `color`, SBUS RGB (Lua scene path), alarm arm/disarm, scenes, camera/WebRTC endpoints, notifications, and the read side of the sensors. `fan` `turn_on` sends `work_mode: automatic`, which the WTP fan coil V2 enum does not contain (it answers with a visible validation error).

### Lua manual Rev. 2026-12-09 (1505 pp) — delta against Rev. 2026-09-28

- New OCPP bus (container `ocpp`: `car_charger`; parent `ocpp_parent_device`) — in `BUS_REGISTRY` since 2026-12-09, not in the Lua bridge.
- TECH RS type names changed: `ch_pump_additional` → `common_ch_additional`, `common_dhw` → `common_dhw_main`; new `common_protect_pump_additional` (the P1 list below still uses the old names).
- New SMesh types (button, co2/co/gas/pressure sensors, rgb_controller, signal_repeater); SBUS/SLINK gain `air_conditioner` and `wind_sensor`; LoRa gains gps_tracker, light_sensor, smoke_sensor; new SBUS parent `weather_station`.
- `set_visibility(visible)` (label `visibility_change_support`) on SBUS/SLINK devices; the integration never reads `visible`, so hidden devices stay entities.
- Blind controllers: new `lift_control_mode` value `remote`; integrator `sync_policy` gains `two_way`.
- Lua runtime: MQTT `publish()` and WebSocket `send()` silently drop messages while not connected (the bridge's startup snapshot can be lost if sent before the broker connection is up); reading a nonexistent property now returns nil instead of raising (weakens the premise of P0 #5, keep the safe getters); event types 51 → 56.

### P1 — new buses / parents not covered (0.9.0)

| Bus / area | Device types (manual) | Notes |
|---|---|---|
| TECH RS (`tech`) | `common_heat_buffer`, `ch_pump_additional`, `common_dhw`, `heat_pump`, `pellet_boiler`, `pellet_ch_main`, `solar`, `ventilation`, `valve`, relays, sensors, `parameters_container` | Whole new bus — add `BusSpec` in `_bus_registry.py`, coordinator fetch, bridge container. Needs REST endpoint check on apidocs + test hub |
| SMesh (`smesh`) | dimmer, energy meter, flood/humidity/light/motion/opening/smoke/temp, `moisture_sensor`, relay | Mostly reuses existing entity classes via `BUS_REGISTRY` |
| Modbus/system modules | `modbus_extender`, `modbus_transceiver`, `lora_gateway`, `ir_remote`, `rf_remote`, `smesh_coordinator`, `techrs_*`, `wtp/sbus_*` extenders/transceivers | Diagnostic-only devices (connectivity, fw) in device registry |
| Event source types | `parent_device_state_changed`, `tech`, `smesh`, `modbus`, `system_module` | Extend bridge containers + parent-device handling |

### P2 — new device types on existing buses

| Type | Bus | HA mapping |
|---|---|---|
| `air_conditioner` | custom device modules | `climate` (modes, fan) |
| `ir_heater` | WTP | `climate`/`switch` |
| `fan_control`, `throttle`, `radiator_actuator` (verify — not referenced in code) | WTP | `fan` / `number` / `sensor` |
| `irrigation`, `irrigation_circuit` | SBUS/SLINK | `valve`/`switch` + duration service |
| `mbus_meter`, `heat_meter`, `water_meter`, `gas_meter`, `inputs_card_with_mbus` | SBUS/SLINK | `sensor` (energy dashboard: water/gas `total_increasing`) |
| `valve_analog_pid`, `switching_valve`, `buffer`, `mpec_valve`, `mpec_module`, `ehi_01_valve`, `ehi_02_valves` | SBUS/SLINK/TECH RS | `valve`/`sensor` |
| `simple_fan_coil` (WTP parent) | WTP | reuse `climate_fan_coil.py` |
| `scene_control_panel` | SBUS/SLINK parent | `event` entities per button |
| Video: `nvr`, `nvr_camera`, `intercom` (+ relay/camera/motion/light/2-state) | video | **Done (unreleased):** camera only for real cameras, intercom relay `switch`, input/motion/call `binary_sensor`, illuminance `sensor`, NVR detections (binary sensors, switches, last-detection sensor). **Open:** PTZ, `set_record_mode`, recorder status |
| Alarm: `satel_alarm_system`, `virtual_alarm_system`, `alarm_zone`, `two_state_output` | alarm | extend `alarm_control_panel.py` |

### P3 — Lua-only features worth evaluating

- `Websocket client` + `ws_client_*` events — could replace MQTT bridge for hubs without a broker.
- New blind properties: `obstacle_detection_enabled`, `overload_detection_enabled`, `keylock_enabled`, `open_duration`/`close_duration`, `calibrate(calibration_command)` → `switch`/`number`/`button` config entities.
- README: keep public manual link; bump to v1.26.0 link once TECH publishes it.

### Execution order

1. P0 #1–#3 (blinds) — one PR, helper-first, then live check on `tablica-wtp` + `sinum-tablica-sbus-1`.
2. P0 #4–#5 (Lua) — bump bridge version, re-upload via `upload_mqtt_bridge` service.
3. P1 TECH RS bus spike: confirm REST endpoints on a hub with TECH RS devices before coding.
4. P2 meters/irrigation (highest user value), then video/alarm.

---

## Archived plans

- [V0.7.0_IMPLEMENTATION_PLAN.md](V0.7.0_IMPLEMENTATION_PLAN.md) — superseded by 0.8.x
- [POST_RELEASE_PLAN.md](POST_RELEASE_PLAN.md) — v0.6.0 post-release (historical)
