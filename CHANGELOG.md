# Changelog

All notable changes to the Sinum (Sinapse) Home Assistant integration are documented here.

---
## Upgrading

### Before You Update
1. **Backup your Home Assistant configuration**: `config/custom_components/sinum/` directory.
2. **Check for breaking changes**: Review the release notes below for your version.
3. **Test in staging first**: If you have a development HA instance, test there first.

### After You Update
1. **Reload the integration**: Go to **Settings** -> **Devices & Services** -> **Sinum** -> **Reload**.
2. **Verify entities**: Check that all entities are still available in **Settings** -> **Devices & Services** -> **Sinum**.
3. **Check automations**: If you use Sinum buttons/events in automations, verify they still trigger correctly.

### Reporting Issues
- Use [GitHub Issues](https://github.com/zaba848/sinapse-sinum-integration-for-home-assistant/issues) for bugs.
- For security vulnerabilities, see [SECURITY.md](SECURITY.md).

---

## [Unreleased]

## [0.10.2] — 2026-12-11

Home Assistant bridge 1.0.1. A hub event lost because its element was deleted in the Sinum app is now reported in the bridge's Status, a hub clock set back no longer blocks notifications, and the bridge guide states the hub's text and notification limits as measured. Home Assistant updates each hub's bridge in place at its next start.

_Tests:_ 2698 passing, 26 skipped (the opt-in live suite among them), 100% coverage on Home Assistant 2026.2.3; the full suite also passes on 2024.12.0 (Python 3.12 and 3.13) and 2026.10.4, and every module imports on 2026.12.2. The in-place update from bridge 1.0.0 to 1.0.1 was run live on a lab hub (firmware 1.26.0-alpha.9) whose bridge another Home Assistant uses.

### Fixed
- **Home Assistant bridge 1.0.1: a lost hub event is reported, and a clock change no longer blocks pushes.** When the Event element of the bridge device was deleted in the Sinum app, a hub event was still reported as sent, so it reached nobody without a trace; it now shows as an error in the bridge's Status sensor. Writing to an element that was changed to another type in the app can no longer end in a Lua error on the hub (not seen on a hub, guarded anyway). After the hub's clock was set back (for example by a time sync), up to ten notifications from the minute before the change kept counting towards the limit of 10 per minute until the clock caught up, so the bridge could refuse pushes as "too many" for as long as the clock had moved; those are now forgotten. The integration updates a hub's 1.0.0 bridge in place at the next start of Home Assistant (same device, your `ha_functions` kept).

### Documentation
- **The bridge guide states the hub's limits as measured** on firmware 1.26.0: a notification title of more than 65 bytes or a message of more than 500 bytes is refused by the hub (the bridge cuts them, so the push still goes out), a text element holds 512 characters, and the hub writes every letter outside ASCII in an event's JSON as a six-character escape, so Polish text fills an event sooner.

## [0.10.1] — 2026-12-11

Fixes and cleanup after 0.10.0. With the WebSocket bridge on, the regular REST refresh runs again every scan interval, and a change pushed while a refresh runs no longer flips back. Parent devices removed from the hub now leave Home Assistant (after two reads in a row without them; helpers of other integrations linked to them stay). The weather, energy and Energy Center sensors share one request per endpoint, WebSocket frames cost less on large installations, and on Home Assistant 2024.12 thermostats no longer ask for a bug report in the log.

**Requires Home Assistant 2024.12 or newer.** The integration declared 2024.1 but could not load on anything older than 2024.12; HACS now stops offering new versions to older installations.

_Tests:_ 2687 passing, 25 skipped (the opt-in live suite among them), 100% coverage on Home Assistant 2026.2.3; the full suite also passes on 2024.12.0 (Python 3.12 and 3.13) and 2026.10.4, and every module imports on 2026.12.2.

### Fixed
- **With the WebSocket bridge on, the regular REST refresh stopped running.** Every hub event postponed the next poll by the full scan interval (Home Assistant's `async_set_updated_data` re-arms the poll timer), so on a hub that sends events more often than every 30 seconds the poll never ran: removed devices, parent devices, schedules, variables and the hub uptime were not refreshed (seen on a lab board: no REST cycle for 30 minutes). WebSocket events, MQTT bridge messages and camera motion events now update the entities without postponing the poll. A WebSocket reconnect now triggers the refresh the documentation promised, and `ws_connect_count` in the diagnostics counts successful connections (it counted closed sessions).
- **A change pushed while a refresh was running could flip back.** A WebSocket event or MQTT bridge message that arrived while a REST refresh still waited for its other requests was overwritten by that refresh's older answer: a light or a setpoint showed the new value, then the old one again for up to one scan interval. Changes pushed during a refresh are now applied again after it. Now that the poll also runs on hubs with frequent events (see above), those hubs would have met this on every cycle.
- **Parent devices the hub no longer lists stayed in Home Assistant.** A controller or module removed from the hub (or moved to another hub) kept its device page with an unavailable connectivity sensor, a problem sensor and a firmware update entity, restored on every start. When two refreshes in a row read the hub's parent device list without them, the integration now removes those devices together with their entities. A failed read, an empty list and a single short list remove nothing, so a hub glitch cannot wipe the parent devices. Entities of other integrations that a user linked to such a device (helpers) are kept, only unlinked from it.
- **Form and service fields without their labels.** The reconfigure dialog showed the raw key `ws_path` and the re-authentication dialog `scan_interval`. The translations of the `scene_id` field of `sinum.upload_mqtt_bridge` were filed under `mqtt_scene_id`, so they were never used, and the README and the real-time guide showed `mqtt_scene_id` in their service examples: the service rejects it, the field is `scene_id`.
- **Bridge commands with a rejected token, a failing listener or an empty title.** With a rejected API token, `sinum.send_notification`, `notify.send_message`, `sinum.call_hub_function` and the hub restart failed with "Unknown error" and a traceback, and an automation stopped even with `continue_on_error`; the REST fallback for notifications did the same on a connection error. They now fail with a readable error. An exception in one bridge entity's handler no longer drops the rest of a WebSocket frame and the connection with it. An empty notification title is sent as "Sinum", as the notify entity already did: the bridge dropped such a push and only its Status sensor said why.
- **Weather, energy and Energy Center sensors made one request per sensor.** Each of them fetched its endpoint by itself every 30 seconds: the eight weather sensors asked the same endpoint eight times, the five battery storage sensors five times. With the default limit of two concurrent requests to the hub they queued behind the regular refresh, and Home Assistant logged "Update of sensor… is taking over 10 seconds". They now share one reader that asks each endpoint once per cycle, one after another, and only the endpoints with an enabled sensor. A failed read still keeps the last value, so the sensors stay available. Unique ids, entity ids and values are unchanged. The Energy Center status sensor (disabled by default) still reads its endpoints by itself.
- **Deprecation warnings on newer Home Assistant.** From 2026.10 the log asked to report two deprecated calls to the integration's author: the stale device cleanup looked devices up with `device_registry.async_get_device` (it stops working in 2027.8), and the CO2 sensor used `CONCENTRATION_PARTS_PER_MILLION` (removed in 2027.8). Both now use calls that work from 2024.12 on: the cleanup searches the hub entry's own devices, and the unit is the plain "ppm". On 2024.12 every thermostat logged a request to file a bug report and gained implicit turn on/off actions that newer versions do not have; the climate entities now opt out of that compatibility shim, so they behave the same on every supported version.

### Changed
- **WebSocket frames cost less on large installations.** Every frame refreshes every entity of the hub, and each parent device entity (connectivity, problem, firmware update) searched the whole parent list for its parent, so the cost of a frame grew with the square of the number of parent devices. The list is now indexed once per refresh. In a benchmark with 3006 entities and 228 parent devices a frame took 21 ms instead of 35 ms (1017 entities: 6.9 ms instead of 8.5 ms). The stale entity cleanup now runs once per refresh that finds removed devices; before, every frame until the next poll started another one.
- **Minimum Home Assistant 2024.12.** The integration declared 2024.1, where it cannot load: it uses APIs that first shipped in 2024.12 (camera WebRTC candidates, the horizontal swing mode). HACS stops offering new versions to older installations. Confirmed by test runs: the full test suite passes on 2024.12.0 (Python 3.12 and 3.13), on 2026.2.3 and 2026.6.4, and on 2026.10.4, the newest version the Home Assistant test plugin supports; on 2026.12.2 every module of the integration imports.

### Internal
- **`binary_sensor.py` split.** The binary sensor descriptions moved to `binary_sensor_bus_descriptions.py`, the bus entity and its builders to `binary_sensor_bus.py`, and the parent device builder to `binary_sensor_parent.py`; `binary_sensor.py` keeps what Home Assistant loads (`PARALLEL_UPDATES`, `async_setup_entry`). Pure moves: unique ids, entity ids and behaviour are unchanged. `tests/test_module_layout.py` checks where each moved name lives and that nothing imports it from its old module.
- **`sensor_virtual.py` split.** The weather sensors moved to `sensor_weather.py`, the `/api/v1/energy` summary sensors to `sensor_energy_center.py` (they share its device), and the automation status sensor to `sensor_automation.py`; `sensor_virtual.py` keeps the virtual thermostat and output group sensors. Pure moves. If your `logger:` configuration names a module: warnings about failed reads of the weather, energy and Energy Center detail endpoints now come from `custom_components.sinum._polled_endpoints` ("Could not update Sinum weather, keeping the last value: …"), no longer from `sensor_virtual` ("Weather update failed", "Energy update failed") or `sensor_energy_center` ("Energy Center flow update failed" and similar). The Energy Center status sensor still logs under `sensor_energy_center`.
- **Polled endpoint names in `const.py`.** The names of the weather, energy and Energy Center endpoints that the sensor platform reads on its own clock, and that interval, are now constants in `const.py` (`POLLED_*`, `POLLED_ENDPOINTS_INTERVAL`) instead of string literals repeated in three modules. Each name is also the coordinator context of its sensors, and a test checks that every such sensor listens to an endpoint that is read.
- **Entity helpers out of `coordinator.py`.** `SinumDeviceAvailableMixin`, `hub_prefixed_name`, `via_device_for` and `_effective_hub_name` moved to `_entity_helpers.py`, and the entity modules import them from there; `coordinator.py` keeps the coordinator. Pure move.
- **Unused constants and attributes removed.** 21 constants in `const.py` that nothing read: WTP, SBUS and LoRa sensor types such as `WTYPE_CO2` (bus sensors come from payload keys, not from the device type), `GATE_STATE_OPEN`, `WICKET_STATE_LOCKED` and `WICKET_STATE_CLOSED`. Also the stale `OPTIONAL_FETCH_BUSES` tuple, the write-only `_last_motion_time` of the camera motion event and the MQTT topic patterns `TOPIC_STATE` and `TOPIC_EVENT`. The wicket switch compares its state with `WICKET_STATE_UNLOCKED` and `WICKET_STATE_OPEN` instead of string literals. `tests/test_constants_in_use.py` fails on a constant that nothing reads, and the development guide no longer tells you to add a type constant for a device that only has sensors.

### Documentation
- Five links to headings that had been renamed (installation guide, Polish real-time guide) point at the right headings again; `tests/test_docs_links.py` checks every in-repository Markdown anchor against GitHub's heading ids.
- The API coverage table lists the scene endpoints the integration calls: activation is `POST /api/v1/scenes/{id}/activate` (the `sinum.run_scene` service and the scene buttons; there is no `call_scene` service), the Lua code is `/lua` and `/lua-extensions`, not `/code` and `/extensions` (checked on a lab hub: the old paths answer 404), and `sinum.upload_mqtt_bridge` writes the scene with `PATCH /api/v1/scenes/{id}`. The single Modbus device endpoint is not used for polling.
- The Polish README has the quality and testing section of the English one (quality gates, hardware tests, the live end-to-end suite, the coverage table), and the test counts in the READMEs and the development guides are current. The READMEs say the shared fixture file holds devices of 6 of the 9 buses (they said all 8), and the development guides say which file in `tests/hardware_in_loop/` is a pytest module (the 20 skipped live end-to-end tests); `tests/test_docs_testing_facts.py` checks both.
- The real-time guide says that push updates do not delay the REST poll, and how to keep the `sinum_device_state_changed` events out of the recorder database when no automation uses them.

### Tests
- A registry snapshot test (`tests/test_registry_snapshot.py`) boots the integration with one hub, with two hubs and with every virtual, WTP, SBUS, LoRa, Modbus and SLink device of the fixture file plus parent devices, an automation, a thermostat output group, the hub Wi-Fi signal and two video devices. It fails when a unique id or a device identifier disappears, or when an entity id changes on the pinned Home Assistant version; newer versions build entity ids differently, so there only unique ids and devices are compared. When `requirements-dev.txt` pins another Home Assistant than the one the file was made with, a test fails until the file is regenerated. After an intended addition, regenerate the file with `SINUM_UPDATE_UNIQUE_ID_SNAPSHOT=1`.
- Translation tests compare every service's fields with `services.yaml` and check that each field of the reconfigure and re-authentication forms has a label; `tests/test_docs_service_examples.py` checks the `sinum.*` service calls in the README and docs against the service fields.
- `tests/test_bridge_real_boot.py` runs the real bridge install through Home Assistant's own setup: a fresh hub gets the bridge with its Status and Hub event entities and notifications reach its `notify` command; a restart adopts it without writing to the hub; an older bridge gets one update that keeps its elements.

## [0.10.0] — 2026-12-10

The Home Assistant bridge: a custom device the integration installs on the hub. It carries notifications on firmware 1.26, which has no REST endpoint for push, sends hub events to Home Assistant and runs hub Lua functions called from Home Assistant. Also a hub restart button and service, a fix for parent devices that share an id across classes, and no more Lua code of custom devices in the diagnostics file.

**Upgrading installs the bridge on every configured hub at the first start** (one custom device named "Home Assistant bridge"). To take it off a hub, call `sinum.remove_bridge`: it deletes the device and turns the option off, so the bridge does not come back.

_Tests:_ 2579 passing, 25 skipped (the opt-in live suite among them), 100% coverage on Home Assistant 2026.2.3 and 2026.6.4.

### Added
- **Home Assistant bridge**: the integration installs one custom device written in Lua on the hub (option `bridge_enabled`, on by default, also for existing entries) and keeps it up to date. Notifications now go through it, so `notify` entities and `sinum.send_notification` work on firmware 1.26, which has no REST endpoint for push (new fields `level`, `users` and `entry_id`: Sinum user ids belong to one hub, so `entry_id` sends through that hub only; without it the push still goes out through every loaded hub). Hub scripts can send events to Home Assistant (`virtual[<id>]:call("event", ...)`, a **Hub event** entity and a diagnostic **Status** sensor), and Home Assistant can run functions from the device's own `ha_functions` Lua extension (`sinum.call_hub_function`, administrators only). New services `sinum.install_bridge` and `sinum.remove_bridge`; the bridge id is in the diagnostics. See `docs/bridge.md`. A live test on firmware 1.26.0-alpha.7, alpha.9 and alpha.10 installed the bridge, pushed to one user, received an event sent through the REST command endpoint, ran a Lua function, hit the push limit and deleted the device. The integration never deletes the device on its own. It reads the device list from the hub before creating (no second bridge when the list failed at startup), follows the device when it is deleted or recreated, and a notification for chosen users fails with an error instead of reaching everyone when the bridge is missing; these paths, adopting an existing bridge after a restart and events sent from hub Lua scripts are covered by unit tests only. Without the bridge, a hub that has no REST push endpoint now answers with an error that says how to turn the bridge on, instead of "This Sinum hub model does not support push notifications".
- Hub restart: the `sinum.reboot_hub` service and a **Restart hub** button on the hub device (`POST /system/reboot`, HTTP 204 on firmware 1.26). The button is disabled by default because a restart interrupts heating control for about a minute, and the service is admin-only.

### Removed
- Stale planning and report documents from the repository root (`V0.7.0_IMPLEMENTATION_PLAN.md`, `PHASE_C_COMPLETION_REPORT.md`, `SESSION_SUMMARY_v0.6.0_v0.7.0_KICKOFF.md`, `POST_RELEASE_PLAN.md`, `.github_release_v0.6.0.md`, `todo.md`), the July probe write-up and its script, the old `docs/live_write_validation_*latest.md` reports and `docs/performance_report.md`, and the one-off scripts `validate_v040_features.py` and `migrate_entity_registry.py`. They stay in the git history.
- `PLAN.md` is no longer tracked; it was already listed in `.gitignore` as a local file.

### Documentation
- `docs/development.pl.md` has the hardware testing section again, so it matches `docs/development.md`; both point at the scripts that exist today, and the README no longer hardcodes a Homebrew path for `ruff` and `mypy`.
- The README (English and Polish) and the installation, entities, real-time and bridge guides describe the bridge option (on by default, also on upgrade), the **Restart hub** button (once enabled it has no administrator check) and the **Hub event** entity. The bridge guide says that hub events arrive only over the WebSocket, that its limits count bytes, that removing the bridge deletes your `ha_functions` code and that the bridge id changes when the bridge is created again. `README.pl.md` no longer says that WebSocket is off by default. The hardware testing commands in the README and both development guides use the scripts' real flags and variables, and `docs/api_coverage.md` lists the endpoints of the bridge and the restart.
- Local reports of `scripts/validate_api_writes.py` (`docs/live_write_validation*.md`) are ignored by git: they name the hub.

### Fixed
- **The diagnostics file carried the Lua code of custom devices**, which can hold keys, URLs or PINs the user wrote and is attached to public issues. Lua code (device and extensions) is now replaced by its length.
- **Parent devices with the same id in different classes showed each other's state.** `/parent-devices` lists the parents of every bus and an id is unique only within one class, but the connectivity sensor, the problem sensor and the firmware update entity of a parent looked it up by id alone, so the first parent with that id won. On a hub with an alarm system and a video parent both with id 1, the video parent's connectivity sensor showed `off` while it was online (found on a lab board through the live Home Assistant). They now match class and id, like the alarm panel and the OCPP charge point already did.

## [0.9.0] — 2026-12-10

The custom device module bus (devices written in Lua in the Sinum app) with entities for every type of the API, backlight settings and light effects for WTP and SBUS devices, and fixes for the alarm panel, the Configure and Reconfigure dialogs and the OCPP auto charge switch. Adds `AGENTS.md`, a guide for coding agents.

_Tests:_ 2417 passing, 23 skipped (the opt-in live suite among them), 100% coverage on Home Assistant 2026.2.3 and 2026.6.4.

### Fixed
- **A wrong alarm PIN looked like nothing happened.** A virtual alarm system answers `arm` and `disarm` with HTTP 200 whatever the PIN and leaves the zone as it was (checked on a lab board with a throw-away alarm system), so Home Assistant showed no error. The panel now compares the zone after the command with what was asked for and raises "The hub did not arm the alarm: check the PIN code" (or disarm). Satel zones follow their panel and may lag behind the answer, so they are not judged this way.
- **The auto charge switch of an OCPP charger was missing on hubs that have other parent devices.** `/parent-devices` lists the parents of every bus and an id is unique only within a class; the charge point was looked up by id alone and could be the parent of another bus (an alarm system, a module, a WTP device). It is now matched by class `ocpp_parent_device` and id. Found by writing the switch on a lab charger.
- **The Configure (options) and Reconfigure dialogs could not open.** The WebSocket path and MQTT topic prefix fields were checked by plain functions inside the form schema; Home Assistant serialises that schema for the frontend and fails on such a field (`Unable to convert schema`), so the dialog showed an error (HTTP 500 when the flow is started over REST). The two text fields are now plain strings; the check runs when the form is submitted and a bad value is reported on its own field (`invalid_ws_path`, `invalid_mqtt_topic_prefix`), with what you typed kept in the form. Found while repointing a Raspberry Pi installation to new hub addresses; the flow unit tests called the steps directly and never reached the serialisation.
- **Alarm zones showed `disarmed` during the whole exit delay.** After `arm` the hub reports `zone_status: exit_time` (checked on a throw-away virtual alarm system on a lab board) and the entity mapped every status except `armed` to disarmed. `exit_time` is now `arming`, `entry_time` is `pending`, and `violated`, `fire`, `emergency` and `flooding` are `triggered`.
- **Reconfigure could not be submitted for an entry without a saved WebSocket path** (most entries): the field defaulted to `None`, which the form rejected (`expected str`). It now defaults to the standard path `/api/v1/ws`.

### Added
- **Hardware tests for the alarm panel and the OCPP switches** (`tests/hardware_in_loop/test_ha_end_to_end.py`, opt-in). The alarm test creates a throw-away virtual alarm system with a random PIN, arms and disarms it through the Home Assistant alarm panel (no PIN, wrong PIN, exit delay) and deletes it again; the OCPP tests change `auto_charge` through the switch and restore it, and send `start_charge` / `stop_charge` to an idle connector (the hub accepts both, nothing starts without a vehicle).
- **Backlight settings for WTP and SBUS devices.** Every device with the `has_backlight` label now has a backlight mode select (`auto`, `fixed`, `off`), a brightness number (0–100 %, changed only in `fixed` mode because the hub answers HTTP 422 otherwise) and two colour lights for the idle and the active LED colour. All are `config` entities. The properties and the 422 rule were checked on lab boards (the original values were restored after each write).
- **Effects on WTP and SBUS RGB controllers.** The user animations of a controller are listed as light effects (plus `off`); choosing one sends `activate_animation`, `off` sends `stop_animation`. Checked on a lab WTP controller: the hub set `active_animation` and `color_mode: animation`, and returned to `temperature` after `stop_animation`.
- **Custom device module.** The `/devices/custom-device-module` bus is read, kept up to date from websocket class `custom_device_module` and cleaned up when a device disappears. Every module type of the API gets entities: relays, dimmers, RGB controllers (with effects), blind controllers, temperature regulators, air conditioners (climate with mode, setpoint, fan speed and swing), measurement sensors, binary sensors, analog inputs and outputs, radiator actuators (valve opening), valves, buttons (events), energy meters, batteries, inverters, car chargers, water, gas and heat meters, heat pumps and domestic hot water (the last two read-only). Checked against the 64 devices of a lab board: no entity raised while reading its state and no unique id repeated. The air conditioner and radiator writes were tried on that board and restored; valves and buttons are built from the API spec because the board has none.
- **Guide for coding agents** (`AGENTS.md`, imported by `CLAUDE.md`). One place for what an AI agent needs before touching the repo: ground rules for a public repository and for real hubs, the commands that run on the current tree (tests, the 100 % coverage gates, ruff, mypy, the cyclomatic complexity gate), the architecture that spans several files (coordinator, bus registry, real-time bridges, entity layout, write path), hub behaviour that unit tests cannot catch, debugging and diagnostics, deployment to a development Home Assistant, the live end-to-end suite, and the release procedure. CONTRIBUTING and the development guide link to it.

### Removed
- **ARM_HOME and ARM_NIGHT on alarm zones.** The hub has one arm command: `arm` takes only the PIN. The integration added a `mode` key the API does not define; a lab board accepted it (HTTP 200) and armed the zone exactly as without it, so the Home and Night buttons did the same as Away. The panel now offers Away only and sends just the PIN. Satel zones have a separate `arm_in_mode` command (modes 0 to 3) that this integration does not use.

### Changed
- **The `color` light of buttons is renamed from "button backlight" to "Widget colour" (Polish: *Kolor kafelka*).** `color` is the tile colour in the Sinum app and does not drive an LED; the real backlight is now the set of entities above. Entity ids and unique ids are unchanged. The light also remembers its last colour when turned off, and turning it on from black no longer writes black again.
- The weekly CI quality dashboard is written to the workflow's job summary instead of being committed to `main` (the branch ruleset has blocked the bot's push since 2026-10-19, so the run failed every week). The stale `docs/ci_quality_dashboard.md` is removed.
- Development tools: mypy 2.4.0 and ruff 0.16.10 (also the pin in `lint.yml`, which was 0.15.17), `actions/setup-python` v7 in every workflow. Checked locally first: no new type errors and no file to reformat in `custom_components/`.

## [0.8.4] — 2026-12-10

Write-path audit against the lab boards and the Sinum local API 1.26.0: every property the integration writes was checked against the hub, and the ones the hub ignores or rejects now use the documented commands.

_Tests:_ 2223 passing, 20 skipped (the opt-in live suite among them), 100% coverage on Home Assistant 2026.2.3 and 2026.6.4.

### Fixed
- **Heat pump manager target temperature.** Setting the temperature wrote `target_temperature.current`, which the hub rejects as read-only (HTTP 422), so the climate entity never changed the setpoint. The value now goes to the key of the active work mode (`heating`, `cooling` or `automatic`); in `fireplace` mode, which has no target temperature, the service call fails with a clear message instead of a silent no-op. Checked on hardware.
- **WTP and SBUS RGB controllers.** Colour, white temperature, brightness and on/off now use the documented device commands (`set_color`, `set_temperature`, `set_brightness`, `turn_on`, `turn_off`). Until now WTP controllers got a PATCH of the generic `color` property, which only recolours the widget in the Sinum app and left the LED untouched (the hub answered 200), and SBUS controllers went through a persistent Lua scene. A colour request on a controller that is off switches it on first. Checked on hardware (WTP and SBUS controllers, firmware 1.26.0-alpha.9 and alpha.7).
- **`fan.turn_on` on fan coils always failed.** Home Assistant calls `async_turn_on(percentage, preset_mode)` positionally; the entity took `preset_mode` first, so every service call raised `TypeError`. The signature now matches, and a `percentage` picks the nearest calibrated gear on analog-output units. Found by the live end-to-end suite; the old unit tests called the entity by keyword and hid it.
- **WTP `fan_coil_v2` could not be switched on again.** Turning a unit on from `off` sent `work_mode: automatic`, which this device rejects (HTTP 422, it only has `off`, `heating`, `cooling`). The unit now goes to the first work mode it accepts (`available_work_modes` when the hub declares them; SBUS units keep `automatic`). Checked on hardware.
- **Bus dimmers: brightness 1 failed.** The lowest Home Assistant brightness rounded to `target_level` 0, which the hub rejects (HTTP 422, the range is 1 to 100). It is now clamped to 1. Checked on hardware.

### Removed
- The alarm zone "bypass" and "unbypass" methods. Nothing in the integration called them (no service, no entity action), and they PATCHed `bypassed` and `pin`, which API 1.26.0 does not know: the hub ignores the request (HTTP 304 on hardware).

### Changed
- SBUS RGB controllers no longer create or use the `_ha_rgb_sbus_<id>` scenes. Earlier versions left such scenes on the hub; the integration does not delete them, so remove them in the Sinum app if you do not need them.
- The "WTP RGB in temperature mode" limitation is gone from the documentation: it described the PATCH path.

### Added
- Live end-to-end scenarios for the heat pump manager, WTP and SBUS RGB controllers and fan coil power (`SINUM_HIL_HEAT_PUMP_MANAGER`, `SINUM_HIL_WTP_RGB`, `SINUM_HIL_SBUS_RGB`, `SINUM_HIL_WTP_FAN_COIL_V2`), and a brightness-1 check in the dimmer scenario.

## [0.8.3] — 2026-12-09

Aligned with the Sinum Lua API manual v1.26.0 (rev. 2026-09-28) and the Sinum local API 1.26.0 documentation (2026-12-09).

### Added
- **Intercom and NVR (video bus)** — an intercom's relay is a switch (`PATCH state`, checked on a lab intercom), its inputs and motion sensor are binary sensors, its light sensor a sensor, and a binary sensor shows an incoming call (WebRTC offer). NVR channels (`nvr_camera`) get a binary sensor per reported detection (motion, person, vehicle, line crossing, intrusion, region enter/exit, tamper, alarm input, face, plate), a Last detection sensor and a switch per detection in `detections_enabled` (`enable_detection` / `disable_detection`). The NVR part follows the API documentation and has not been checked against a real recorder.
- **OCPP car chargers** (Sinum API 1.26, bus `ocpp`) — per charger: connector status, charge power, vehicle battery, temperature, energy charged (total and today), per-phase power/voltage/current, binary sensors (charging, vehicle connected, problem), a charging switch (`start_charge` / `stop_charge`) and the charge point's `auto_charge` switch. Firmware without `/devices/ocpp` (404) creates nothing. Implemented from the API documentation; not yet checked against a real charger (the lab boards run firmware 1.26.0-alpha.7 to alpha.10, which have no such endpoint).
- **WTP blind tilt** — WTP `blind_controller` now exposes `SET_TILT_POSITION` when the hub reports `current_tilt`/`target_tilt` (same auto-detection as SBUS).

### Fixed
- **Blind, gate and wicket commands did nothing on firmware 1.26** — the hub ignores the old `PATCH {"command": ...}` body (HTTP 304, no effect) and the client counted that as success, so Home Assistant showed no error while the blind stayed put. Commands now use the documented `POST /devices/<bus>/<id>/command/<command>`: `up`, `down`, `stop`, `open {open}` and `tilt {tilt}` for blinds and virtual blind integrators, `full_open` / `close` / `stop` for gates, `lock` / `unlock` for wickets. Hubs without that endpoint (404) still get the old PATCH. Verified on a WTP blind, an SBUS blind and a virtual integrator (firmware 1.26.0-alpha.7 and alpha.9).
- **Fan coil gear did nothing** — climate fan mode and fan presets sent the gear as a dotted key (`fan.manual_fan_gear`), which the hub ignores (HTTP 304), so Home Assistant showed no error while the gear stayed put. It is now sent as the nested object `{"fan": {"manual_fan_gear": ...}}`. Verified on SBUS fan coils (climate and fan entities).
- **Colour, colour temperature and brightness of virtual dimmer/RGB integrators failed** — `led_color` and `white_temperature` are read-only (the hub answered "Parameter is read only"). The integrator light now uses the documented `set_color`, `set_temperature`, `set_brightness`, `turn_on` and `turn_off` commands. Verified on a lab integrator.
- **An unreachable hub held Home Assistant's startup for minutes** — the first refresh sent every endpoint request and each waited for its own connect timeout (17 requests, two at a time, 25 s each: about 224 s per dead hub, seen on a Raspberry Pi with six unreachable hubs). While the hub is unknown or the last cycle failed, the coordinator now asks for the hub info first and stops there when the hub cannot be reached; healthy cycles are unchanged.
- **Relays and sensors of an intercom appeared as cameras** — every device of the video bus became a camera entity. Only cameras (`ip_camera`, `onvif_camera`, `nvr_camera`, `intercom`) are cameras now; the other intercom parts have their own entities (see Added).
- **Gate showed "opening"/"closing" for commands the hub ignored** — a gate command that does not apply (for example `close` while the gate waits for the next step of its step-by-step cycle) is answered with HTTP 304 and no longer sets a made-up state; a gate without a close-status sensor (`no_move` / `moving`) reports an unknown position instead of "open".
- **WTP blinds never showed opening/closing** — firmware 1.26 sends no `action_in_progress` for blind controllers. Movement is now derived from target vs. current opening unless the hub reports an explicit idle flag.
- **Blind tilt offered or hidden wrongly** — tilt is offered when the hub advertises `percent_tilt_control` (or reports tilt values), now also for virtual blind integrators, which also snap positions to 0/50/100 % when they lack `percent_opening_control`.
- **Uncalibrated blinds silently ignored commands** — when the hub reports `configuration_completed: false`, open/close/position/tilt now raise a clear "not calibrated" error instead of sending a command the hub drops. Stop is still allowed.
- **Blind position on controllers without `percent_opening_control`** — the hub only accepts 0/50/100 % there; requested positions are snapped to the nearest step (only when the hub reports `labels`).
- **MQTT bridge published the wrong device on overlapping IDs** — `find_device()` now resolves the bus from `event.source.type` (IDs are unique per bus only, e.g. `wtp[5]` ≠ `sbus[5]`); events from buses the bridge doesn't cover are no longer misattributed. Bridge bumped to v0.8.3 and now publishes `current_tilt`, `target_tilt`, `configuration_completed`, `labels` — re-upload with `sinum.upload_mqtt_bridge`.
- **`sinapse_api.lua` `/sinapse/floors` returned `[]`** on firmware where `floor.level` was removed.

### Changed
- **`SinumClient.command_device(bus, id, command, body)`** is the one way to run a device command; `_bus_registry.bus_command_method` / `virtual_command_method` bind it to a bus. HTTP 304 on the command endpoint is accepted as "nothing to do" (verified: `stop` on an idle blind).
- **Protocol contract tests** pin the documented command endpoint instead of the legacy PATCH body they used to assert.
- **WTP/SBUS blind entities** share one `cover_bus.SinumBusBlindCover` base (store/PATCH via `_bus_registry`); `cover_wtp.py`/`cover_sbus.py` are thin subclasses.

### Quality
- **Live end-to-end suite** (`tests/hardware_in_loop/test_ha_end_to_end.py`, opt-in): a real Home Assistant core against a real hub; it calls Home Assistant services, reads the hub back over the raw API and restores the state. Run on three lab boards (firmware 1.26.0-alpha.7, alpha.9, alpha.10) with Home Assistant 2026.6.4. Hardware docs and the README tested-hubs table are refreshed.
- 2205 tests passing, 15 skipped (10 are the opt-in live suite); 100% coverage. Lua scripts are now executed in tests (`lupa`, `tests/test_lua_scripts_runtime.py`).

## [0.8.2] — 2026-07-15

### Added
- **`diagnostics.py` performance metrics** — `last_update_duration_ms`, `last_update_success_time`, `fetch_failure_count` on the coordinator; HTTP request/retry/coalescing counters (`SinumClient.request_stats`); WS `ws_connect_count`/`ws_reconnect_count` lifetime totals. All read-only, surfaced through HA's existing diagnostics download — no new entities.
- **`coordinator.ws_bridge`** — the WS bridge is now attached to the coordinator in `lifecycle.start_ws_bridge`, mirroring the existing `coordinator.mqtt_bridge` pattern.

### Changed
- **`patch_wtp_device`/`patch_sbus_device` dispatch** — consolidated across `_climate_bus_mixin.py`, `fan.py`, `select.py`, `light_dimmer_bus.py`, `light_button.py`, `light_rgb.py` to use the shared `_bus_registry.bus_patch_method()` (the pattern `switch_bus.py` already used).
- **Store-lookup duplication** — `light_button.py`, `light_rgb.py`, `_climate_bus_mixin.py`, `event.py`, `sensor_bus.py` now delegate to `_bus_registry.bus_store()` instead of hand-rolled `wtp_devices`/`sbus_devices` ternaries.

### Fixed
- **CI coverage gate** — closed an 8-line gap (unreachable `bus_patch_method()`/`bus_store()` None-guards, added for mypy's Optional narrowing) that had silently dropped global coverage to 99.86% in the previous release cycle.

### Quality
- 1971 tests passing, 5 skipped.
- ruff ✅ | mypy ✅ | coverage 100% (global + all per-module gates) ✅

## [0.8.1] — 2026-07-08

### Added
- **`_bus_registry.py`** — central bus routing (`bus_store`, `bus_patch_method`); replaces 6 inline store dicts across websocket, mqtt, switch_bus, binary_sensor, sensor_bus.
- **`services.py`** — HA service handlers extracted from `__init__.py`.
- **7 lifecycle multi-hub tests** — unload/reload/remove scenarios in `test_full_platform_setup.py` and `test_init_setup.py`.
- **JWT sanitization gate** — public artifacts must not embed JWT tokens.
- **Coverage gates** — extended to `websocket`, `lifecycle`, `sensor_modbus`, `services`.
- **`PLAN.md`** — maintenance cycles roadmap and release status.

### Changed
- **Coordinator fetch** — device collection loop driven by `BUS_REGISTRY`.
- **Reconfigure flow** — WebSocket path field editable without removing the integration.
- **MQTT/WS routing** — `slink`, `modbus`, `video` sources routed via bus registry.
- **binary_sensor store lookup** — explicit bus store resolution (no silent WTP fallback).
- **Modbus sensor split** — device-type descriptions moved into `sensor_modbus_descriptions.py`; `sensor_modbus.py` now contains entity classes and builders only.
- **`deploy_rpi.sh`** — single tar-over-SSH session (fixes intermittent auth failures); accepts `504` as valid restart response.
- **Documentation** — README updated to 15 platforms and ~1940 tests; hardware validation reports sanitized.

### Quality
- 1940 tests passing, 5 skipped.
- ruff ✅ | mypy ✅ | CC ≤ 4 everywhere ✅

## [0.8.0] — 2026-07-07

### Security
- **WebSocket log redaction** — connection logs now redact `access_token` query values before writing URLs to Home Assistant logs.

### Added
- **Full platform setup harness** — `test_full_platform_setup.py` boots the real HA config-entry pipeline and inspects entity/device registries for cross-platform wiring bugs.
- **Public artifact sanitization gate** — `test_public_artifact_sanitization.py` blocks private lab IPs from docs, scripts and CI workflows.
- **Release metadata gate** — `test_release_metadata.py` keeps manifest, pyproject, README badges and CHANGELOG in sync.
- **Coverage gate tests** — `test_coverage_gates.py` validates per-module coverage thresholds.

### Changed
- Release metadata and public documentation resynchronized with the `0.8.0` release line.
- Hardware validation scripts and CI workflows updated for token-per-hub auth and sanitized public reports.

### Quality
- 1912 tests passing, 5 skipped.
- ruff ✅ | mypy ✅ | CC ≤ 4 everywhere ✅

## [0.7.9] — 2026-07-03

### Changed
- **Maintainability pass** — API transport/response handling, RGB light helpers and config-flow helpers were further split into focused modules.
- **MI quality target reached** — all runtime modules report Maintainability Index grade A while keeping the existing CC ≤ 4 rule.

### Quality
- 1890 tests passing, 5 skipped.
- ruff ✅ | mypy ✅ | CC ≤ 4 everywhere ✅

## [0.7.8] — 2026-07-03

### Changed
- **Device API mixin extraction** — moved bus CRUD endpoints into `_api_devices.py`, keeping `api.py` focused on transport/auth.
- **Switch platform split** — virtual and bus switch implementations moved into `switch_virtual.py` and `switch_bus.py`.
- **Climate platform split continued** — fan coil, heat pump manager and bus-climate mixin code moved into focused modules.
- **Parent and optional sensor cleanup** — parent binary sensors and optional sensor setup moved out of the main platform files.

### Quality
- 1890 tests passing, 5 skipped.
- ruff ✅ | mypy ✅ | CC ≤ 4 everywhere ✅

## [0.7.7] — 2026-07-02

### Added
- **Fan-coil mode select** — fan coil work mode is exposed through the `select` platform.
- **Energy Storage sensors** — Energy Center storage status/details are exposed when supported by hub firmware.

### Changed
- **API mixins** — scene/automation/schedule and energy/weather/Lua hub-info methods moved into dedicated mixins.
- **Cover split** — WTP and SBUS blind covers moved into bus-specific modules with shared cover helpers.
- **WebRTC session manager** — WebRTC session state moved out of `coordinator.py`.
- **Lifecycle extraction** — realtime bridge startup/shutdown and stale entity cleanup moved into `lifecycle.py`.
- **Sensor descriptions DRY pass** — shared WTP/SBUS sensor descriptions are generated from common kwargs.

### Quality
- 1890 tests passing, 5 skipped.
- ruff ✅ | mypy ✅ | CC ≤ 4 everywhere ✅

## [0.7.6] — 2026-07-02

### Added
- **FAN platform** — fan coil gear control is exposed as native Home Assistant fan entities.
- **Energy Center sensors** — flow monitor, total consumption and total production sensors are exposed when `/api/v1/energy-center/*` is available.
- **Integration-style tests** — coordinator data flow to entity values is covered for representative sensors, climate and fan entities.

### Changed
- **Climate split** — the former large `climate.py` was split into virtual, bus, fan-coil and heat-pump focused modules.
- **Light split** — the former large `light.py` was split into RGB, dimmer, bus dimmer and button-light focused modules.

### Fixed
- Energy Center sensors now use live-validated API field paths for current flow, consumption and production.

### Quality
- 1849+ tests passing during the release series, increasing to 1890 after the following refactor passes.
- ruff ✅ | mypy ✅ | CC ≤ 4 everywhere ✅

## [0.7.5] — 2026-07-02

### Removed
- **`scene.py` deleted** — dead code (0% coverage, not registered in PLATFORMS, used obsolete `hass.data[DOMAIN]` pattern). Scenes are already exposed via the `button` platform (`SinumSceneButton`).

### Tests
- **+54 tests** (1 689 → 1 743 passing) covering motion event entities (`SinumMotionEvent`), coordinator motion dispatch, `device_trigger` scene-activated paths, `__init__` service handlers (`run_scene`, `upload_mqtt_bridge`), notification error paths, WS bridge start failure/stop, stale cleanup callback, alarm night/unbypass errors, binary sensor gear-absent and status-fallback paths, camera `url3` attribute and `async_is_supported` parse exception, WebSocket reconnect-attempt reset, config flow host normalisation, WebSocket path validator, probe-retry exhaustion, and SLINK scale factor.
- **100% line coverage** on all 28 modules — first time the integration has zero missing lines.
- Smoke check extended with LoRa/SLINK/Modbus optional endpoints and LoRa device EUI/firmware report.

---

## [0.7.4] — 2026-07-01

### Changed
- **Hub name prefix only in multi-hub setups** — device names no longer carry the hub name prefix (e.g. `tablica-wtp: Energy Meter 1`) when only one Sinum hub is configured. The prefix is added automatically when two or more hubs are active so device names stay unique across HA. Applies to all entity types using `SinumDeviceAvailableMixin.device_info` and `hub_prefixed_name` (parent, camera, event, schedule, update, sensor_virtual entities).

## [0.7.3] — 2026-07-01

### Added
- **LoRa device EUI and firmware in device registry** — `sensor_bus.py` and `binary_sensor.py` now populate `serial_number` (from the LoRa EUI field) and `sw_version` (from `software_version`, e.g. `ACW THO v4.x/v5.x`) in the HA device registry for all LoRa-bus entities. Verified on live ACW THO temperature + humidity sensor on `sinum-lora` hub.

### Quality
- 1682 tests passing (↑ 4 new LoRa device-info tests over v0.7.2).
- ruff ✅ | mypy ✅ | CC ≤ 4 everywhere ✅

## [0.7.2] — 2026-07-01

### Added
- **Hub firmware version sensor** — each configured hub now exposes a diagnostic `Firmware version` sensor (translation key `hub_firmware`) showing the hub firmware string (e.g. `1.24.0-alpha.4`). Extra attributes include `device_type` and `api_version` when available. The sensor is always created; `native_value` returns `None` when the hub info endpoint does not include a `version` field.
- **Integration title "Sinapse"** — added `"title": "Sinapse"` to `strings.json` and `pl.json` so the integration appears as "Sinapse" in the HA integrations UI (Settings → Devices & Services).

### Fixed
- **Ruff CI pin** — `.github/workflows/lint.yml` now installs `ruff==0.15.17` explicitly, preventing silent CI failures caused by upstream ruff breaking changes.
- **`camera.py` noqa cleanup** — removed spurious `# noqa: ARG002` comment from `async_camera_image` parameters; `ARG002` is not in the project's ruff select set, so the hint was misleading.

### Quality
- 1678 tests passing (↑ 3 new hub firmware sensor tests over v0.7.1).
- ruff ✅ | mypy ✅ | CC ≤ 4 everywhere ✅

## [0.7.1] — 2026-06-30

### Added
- **Camera RTSP for stills** — `SinumCamera` now sets `use_stream_for_stills = True`. When RTSP credentials are available (hub returns unmasked password), HA uses the RTSP stream to generate thumbnail images instead of polling the hub's HTTP snapshot endpoint. Falls back to hub snapshot when RTSP is unavailable.
- **RTSP URL caching** — `stream_source()` caches the result of the hub credential fetch so the individual device endpoint is called at most once per camera lifetime. Failed API calls are retried on next invocation; masked passwords are cached as `None` (no pointless retries).

### Fixed
- Removed unused `_VIDEO_STATUS_OFFLINE` constant from `camera.py` (IDE hint).
- Production hub IP addresses replaced with generic placeholders (`<WTP_HUB_IP>` etc.) in `PLAN.md`, `HARDWARE_TEST_PLAN.md`, and HIL script docstrings.
- Real hub IPs replaced with `10.0.0.x` placeholders in unit tests (`test_init_setup.py`, `test_config_flow.py`, `test_retry_integration.py`).

### Quality
- 1675 tests passing (↑ 4 new camera caching tests over v0.7.0).
- ruff ✅ | mypy ✅ | CC ≤ 4 everywhere ✅

## [0.7.0] — 2026-06-30

### Added
- **Camera motion events via WebSocket** — `motion_detected` WS event type is now dispatched from the WebSocket bridge to the coordinator and surfaced as a Home Assistant `EventEntity` on video camera devices. Automations can trigger on camera motion without polling.
- **SBUS blind position feedback via WebSocket** — `device_state_changed` events now update `current_opening` and `current_tilt` fields on SBUS blind controller entities in real time, eliminating the poll-interval lag for cover position.
- **Alarm ARM_HOME and ARM_NIGHT modes** — `SinumAlarmZone` now supports `ARM_HOME` and `ARM_NIGHT` in addition to the existing `ARM_AWAY`. The correct `mode` field (`home`/`night`/`away`) is included in every arm command.
- **Zone bypass / unbypass** — `async_bypass_zone` and `async_unbypass_zone` service calls let automations temporarily disable alarm zone sensors with a PIN. Bypassed zones are exposed in `extra_state_attributes`.
- **Scene device triggers** — Sinum scenes are now exposed as HA Scene entities and appear as `scene_activated` Device Triggers in the automation editor, alongside the existing `pressed` button triggers.

### Fixed
- `_motion_events` is now initialized in `SinumCoordinator.__init__` instead of lazily guarded by `hasattr`, fixing a mypy type error and making the attribute visible to static analysis.
- `_handle_special_event` now accepts `str | None` as the event type parameter, matching the actual return type of `dict.get("type")` and eliminating the mypy `[arg-type]` error.

### Quality
- 1671 tests passing (↑ 4 over v0.6.0 pre-release; ↑ 23 over v0.6.0 tag).
- 4 new unit tests for P5.2 camera motion WS event routing in `test_websocket.py`.
- ruff ✅ | mypy ✅ | CC ≤ 4 everywhere ✅

## [0.6.0] — 2026-07-01

### Added
- **WebSocket exponential backoff** — Reconnection now uses exponential delays (5 → 10 → 20 → 40 → 60s max) instead of fixed 5s. Prevents connection storms during hub restart or network flaps.
- **WebSocket enabled by default** — New installations now have real-time transport enabled automatically (default: `WS_ENABLED: true`). Existing entries may require manual update if pre-0.6.0.
- **WebSocket debug logging** — Unhandled event types now logged at DEBUG level for observability. Enables passive detection of new WS event types without silent failures.
- **HACS metadata** — Added `homeassistant: 2024.1.0` field to hacs.json for HACS compliance and visibility.

### Security
- **README IP removal** — Removed all production hub IP addresses from Tested Hubs table and documentation. Production hub URLs now accessed only via environment variables or CI secrets.

### Changed
- All 5 tested hubs confirmed stable on WebSocket transport as of 2026-06-30 (smoke, API coverage, HIL, WS checks all PASS).
- Entity count updated: "over 3 800 Sinum registry entities" (cleaned up v0.5.18/19 collision registry).
- README Quick Start: Step 4 simplified to "WebSocket real-time transport is enabled by default."

### Quality
- All 1648 existing tests pass with new exponential backoff and default-true WS behavior.
- ruff ✅ | mypy ✅ | CC ≤ 4 everywhere ✅

## [0.5.21] — 2026-06-30

### Security
- Removed committed live-hub credentials from hardware test documentation and smoke runner defaults. Hardware validation now reads credentials from environment variables or CI secrets only.

### Changed
- `scripts/hardware_smoke_check.py` now supports arbitrary `LABEL=URL` hub lists via `SINUM_SMOKE_HUBS` or repeated `--hub` arguments, including per-hub token variables such as `SINUM_SBUS_TOKEN`.
- `hardware-nightly.yml` now runs the real read-only smoke runner on a LAN self-hosted runner instead of mocked/unit-only checks.
- HIL WebSocket script now redacts the access token in connection logs.
- Live write validation now uses the current `SinumClient` API names and keeps alarm writes gated by `SINUM_ALARM_TEST_PIN`.
- README, development docs and implementation plan refreshed for v0.5.21 / 1 648 passing tests.

## [0.5.20] — 2026-06-30

### Quality
- **100% test coverage** on `api.py`, `coordinator.py`, `websocket.py` — added 32 tests covering: `session` property, `ensure_push_auth` login paths, 404/500 status errors, SLINK get/patch, video snapshot edge cases, `hub_name` property, `_device_class` empty branch, `SinumDeviceAvailableMixin.device_info` hub-prefix paths, WebRTC video stream message handlers (answer, candidate, bye/error).

### Changed
- Test count: 1636 → 1648

## [0.5.19] — 2026-06-30

### Fixed
- **Hub prefix for remaining platforms** — `camera.py`, `sensor_virtual.py`, `sensor_schedule.py`, `event.py`, `binary_sensor.py`, `update.py` now use `hub_prefixed_name()` for all device names. All entity platforms now produce unique device names across multiple Sinum hubs with no `_2`/`_3` collisions.

### Changed
- Test count: 1616 (unchanged — existing camera and virtual sensor tests updated with `hub_name = ""` fixture)

## [0.5.18] — 2026-06-30

### Fixed
- **Per-phase sensor names** — `phase_voltage`, `phase_current`, `phase_active_power` translation keys replaced by unique per-phase keys (`phase_1_voltage`, `phase_2_voltage`, `phase_3_voltage`, etc.). Eliminates 30 within-device entity_id collisions for 3-phase energy meters.

### Added
- 9 new translation keys per-phase (L1/L2/L3) in PL (Napięcie L1…) and EN (Phase L1 Voltage…)

### Migration — entity registry cleanup
After deploying v0.5.18, run `scripts/migrate_entity_registry.py` on the RPi host to remove stale `_2`/`_3` collision entries from the entity registry. HA will regenerate them with clean entity_ids on next restart. **Backup is created automatically.**

## [0.5.17] — 2026-06-30

### Fixed
- **Multi-hub entity_id collisions** — `SinumDeviceAvailableMixin.device_info` now prefixes every device name with the hub name (e.g. `tablica-wtp: Energy Meter 1`), so identical device names on different hubs produce distinct entity_ids without `_2`/`_3` suffixes.
- **Within-device collision** (`sensor.energy_meter_18_2`) — `total_active_power` and `energy_consumed_total` in `_MODBUS_ENERGY_METER_SENSORS` now have `translation_key` so both sensors get a distinct entity name suffix.

### Added
- `SinumCoordinator.hub_name` property returning the hub hostname/name from `hub_info`
- Translation keys `active_power` (PL: Moc aktywna) and `energy_consumed_total` (PL: Energia skumulowana)

### Changed
- Device names in HA now include hub prefix: "tablica-wtp: Energy Meter 1". Entity_ids stay stable (stored by unique_id).

## [0.5.16] — 2026-06-30

### Added
- **Modbus: heat_pump sensors** — 7 sensors: outdoor temp, heating supply/return, buffer temp, hot gas temp, compressor frequency, running hours (all disabled by default; temperatures use 0.1°C scale)
- **Modbus: inverter sensors** — 5 sensors: PV active power, grid active power, energy produced/fed today and total
- **Modbus: battery sensors** — 4 sensors: SoC (%), charge power, energy charged/discharged total
- **Modbus: car_charger sensors** — 5 sensors: charge power, current, voltage, energy charged total/today
- **Modbus: common_dhw_main sensors** — 2 sensors: DHW temperature, DHW target temperature
- **17 new translation keys** (PL + EN + strings.json) for all new sensor names
- **17 new tests** for all new modbus device types in `test_modbus_sensor.py`

### Changed
- Test count: 1605 → 1616

## [0.5.15] — 2026-06-30

### Added
- **SLINK bus support** — new device bus type discovered on Sinum hubs. Integration now fetches `/api/v1/devices/slink` and exposes:
  - **`relay`** devices as `switch` entities (on/off via PATCH, identical control path to SBUS/WTP relays)
  - **`energy_meter`** devices as `sensor` entities: `active_power`, `current`, `energy_consumed_total`, `energy_consumed_today`, `energy_consumed_yesterday`
  - SLINK devices are fetched in parallel with all other bus collections on every coordinator refresh cycle
- **Coordinator WebRTC tests** — 15 new unit tests covering all `SinumCoordinator` WebRTC methods: `register_webrtc_session`, `dispatch_webrtc_answer`, `dispatch_webrtc_candidate`, `dispatch_webrtc_error`, `close_webrtc_session`, `forward_webrtc_candidate`, `video_device_ips` — coordinator now at 97% line coverage
- **SLINK tests** — 30 new tests covering relay switch (turn on/off, availability, error handling), energy_meter sensors (all 5 fields), `build_slink_sensor_entities`, and `_apply_optional_stores` with SLINK data

### Changed
- `SinumBusRelaySwitch.async_turn_on/off` refactored to single `_patch_state` helper (eliminates duplication, adds SLINK branch)
- `_apply_optional_stores` refactored to data-driven loop (CC ≤ 4)
- Test count: 1560 → 1605

## [0.5.14] — 2026-06-29

### Fixed / Improved
- **Camera: HLS + WebRTC both available** — refactored camera WebRTC from native entity override to a registered `SinumWebRTCProvider`. Cameras now expose both HLS and WebRTC in their `camera_capabilities`, eliminating the "N elements incompatible with selected player" message when using Chromecast or other HLS-only players. WebRTC is still preferred for low-latency in-browser viewing.
- **Lint cleanup** — fixed ruff F841/F401/F541/E702/E741 errors in `scripts/validate_api_writes.py` and `scripts/validate_v040_features.py`.
- **API test coverage** — added tests for `post_video_stream_offer` and `post_video_candidate` (payload structure, `ice_servers: []`, ICE candidate forwarding, `sdp_m_line_index=None` default).

## [0.5.13] — 2026-06-29

### Fixed / Improved
- **WebRTC streaming — trickle ICE support**: updated to HA 2026.6 native WebRTC API (`async_handle_async_webrtc_offer` + `send_message` callback). Hub uses **go2rtc** internally and sends ICE candidates via trickle ICE (separate `candidate` WS messages). The integration now forwards each candidate to the HA frontend via `WebRTCCandidate`, enabling proper peer-to-peer connection setup and smoother streaming.
- **ICE server format fix**: hub rejects external STUN servers — changed `ice_servers` in SDP offer from `[{urls: stun:...}]` to `[]`. Hub manages ICE internally.
- **Browser → hub ICE forwarding**: `async_on_webrtc_candidate` now posts browser ICE candidates back to hub via `POST /api/v1/devices/video/{id}/stream` with `type: candidate`.
- **Session tracking**: WebRTC sessions are now keyed by `session_id` (string UUID) rather than `device_id` (int), allowing multiple simultaneous sessions and proper cleanup via `close_webrtc_session`.
- **Bug fix in coordinator**: stray `self.removed_ids = {}` inside `reject_webrtc_answer` (which reset stale-device tracking on every WebRTC rejection) moved to `__init__`.

### Internal
- `coordinator.py`: replaced `_webrtc_futures` (Future-based) with `_webrtc_sessions` dict and `dispatch_webrtc_answer/candidate/error` + `close_webrtc_session`.
- `websocket.py`: added `_dispatch_video_message` + `_handle_video_candidate` for trickle ICE; updated all handlers to use `session_id`.
- `camera.py`: removed old `async_handle_web_rtc_offer → str`; added `async_handle_async_webrtc_offer`, `async_on_webrtc_candidate`, `close_webrtc_session`.
- `api.py`: `post_video_candidate()` for forwarding browser ICE candidates; `post_video_stream_offer` now sends empty `ice_servers`.

## [0.5.12] — 2026-06-29

### New Features
- **Camera WebRTC streaming**: clicking play on a Sinum camera now opens a live video stream via WebRTC. The hub exposes a `/api/v1/devices/video/{id}/stream` WebRTC signaling endpoint (POST SDP offer → hub sends SDP answer via WebSocket). HA frontend calls `async_handle_web_rtc_offer()` → integration proxies the signaling → real-time video in the HA dashboard and media browser.
- All camera entities now declare `CameraEntityFeature.STREAM` (previously only `ip_camera`/`onvif_camera`). `_attr_frontend_stream_type = StreamType.WEB_RTC`.

### Internal
- `coordinator.py`: `register_webrtc_future`, `resolve_webrtc_answer`, `reject_webrtc_answer` — per-device Future registry for async WebRTC answer delivery.
- `websocket.py`: handles `video_stream_message` WS events (`type: answer/bye/error`) and resolves/rejects pending WebRTC futures.
- `api.py`: `post_video_stream_offer()` + `API_VIDEO_STREAM` constant.

### Tests
- `TestCameraWebRtc` (4 tests): `frontend_stream_type`, offer resolved by coordinator, timeout raises `HomeAssistantError`, bye/error rejects future.
- `TestCameraFeatures`: all camera types now have `STREAM` feature (was only streamable types).

## [0.5.11] — 2026-06-29

### Bug Fixes
- **Camera entity naming**: `SinumCamera.name` now returns `None` (entity represents the whole device). Previously the camera name was used for both device name and entity name, causing HA to display it twice (e.g. "rejestrator 1 rejestrator 1"). Now shows correctly as "rejestrator 1".
- **Camera device merging**: removed MAC address from `device_info["connections"]`. Multiple camera channels on the same DVR share one MAC address; including it caused HA to merge all channels into one device with a wrong name.

### Tests
- **camera platform**: `test_name_from_device` → `test_name_is_none`, `test_name_reflects_live_rename` → `test_device_info_name_reflects_live_rename`, `test_device_gone_from_coordinator_returns_empty` updated; `test_mac_in_connections` → `test_no_connections`.

## [0.5.10] — 2026-06-29

### New Features
- **`sinum.run_scene` service**: trigger a Sinum hub Lua scene by numeric ID from HA automations and scripts. Complements the existing scene button entities. Registered with the same `entry_id` routing pattern as other multi-hub services. EN + PL translations added.

### Bug Fixes
- **`sinum.run_scene` unload**: service is now correctly removed when the last Sinum config entry is unloaded (was missing from the cleanup loop).

### Improvements
- **Diagnostics**: video devices (cameras) are now included in HA diagnostic reports. Camera credentials (`login`, `password`) are redacted to `**REDACTED**`. `video_count` added to bus counts.
- **Docs**: camera section updated in `entities.md` and `entities.pl.md` — live RTSP streaming is supported (previously incorrectly stated as unavailable).

### Tests
- **notify platform**: 18 new tests — `async_send_message`, default title, `SinumNotSupportedError` → `HomeAssistantError`, setup, hub info edge cases.
- **camera live updates**: 4 tests verifying that `SinumCamera` properties reflect coordinator changes pushed via WebSocket without HA lifecycle overhead.
- **diagnostics**: video device redaction tests + fixture alignment.
- **`sinum.run_scene`**: 2 integration tests (single hub, explicit `entry_id`).
- **Total: 1 546 tests** across 46 files

## [0.5.9] — 2026-06-29

### New Features
- **Camera support**: IP cameras and ONVIF cameras configured in the Sinum hub are now exposed as HA `camera` entities.
  - Snapshots fetched via hub proxy endpoint (`/api/v1/devices/video/{id}/snapshot`).
  - Live streaming (`CameraEntityFeature.STREAM`) enabled for `ip_camera` and `onvif_camera` types — HA proxies RTSP via its internal stream engine; the URL is never sent to the browser.
  - `stream_source()` calls the individual device endpoint to obtain unmasked credentials (the list endpoint masks passwords as `*******`); returns `None` when hub still masks credentials, HA falls back to snapshot-only mode.
  - Camera attributes exposed: `video_type`, `ip`, `port`, `url_path`, `mac`, `status`, `purpose`, `room_id` (passwords and login credentials never exposed in entity state).
  - Brand populated from hub `variant` field (e.g. `hikvision`); `generic` variants return `None`.
  - Availability follows coordinator `last_update_success` (standard `CoordinatorEntity` pattern).
- **Total: 1 516 tests** across 45 files

## [0.5.8] — 2026-06-29

### Bug Fixes
- **WTP temperature regulator sensor: 0.0°C → unavailable**: regulators without a physical sensor previously showed `0.0°C`; now correctly report "Unavailable" when the hub sends `temperature: 0`. Achieved by setting `zero_is_unavailable=True` on the `wtp_regulator` temperature sensor description.

### Code Quality
- **mypy clean**: fixed `light._is_button_with_color` signature — `dev_type: str` widened to `str | None` (was flagged by mypy as incompatible with `device.get("type")` return type).
- **Total: 1 499 tests** across 44 files

## [0.5.7] — 2026-06-26

### Documentation
- **PL docs complete**: added `docs/installation.pl.md`, `docs/entities.pl.md`, `docs/real-time.pl.md`, `docs/development.pl.md` — full Polish translations of all 4 docs files; README.pl.md now links to `.pl.md` versions
- **EN↔PL language switchers**: all 4 EN docs now include `· Polski` links; all PL docs link back to EN
- **Official Sinum resources section**: added to both READMEs with links to `apidocs.sinum.tech`, Lua scripting manual PDF, Sinum FAQ, knowledge base, and Google Home integration guide
- **Translations `upload_mqtt_bridge`**: service added to both `translations/en.json` and `translations/pl.json` (was missing)

### Code Quality
- **Ruff lint clean**: 32 ruff errors fixed (22 auto-fixed + 10 manual): import sorting, unused imports, `SIM117`/`SIM105`/`SIM102` simplifications, F821 forward refs removed, HIL `C901` suppressed

## [0.5.6] — 2026-06-26

### Quality — Code & Tests
- **websocket.py 100% coverage**: +10 tests covering `_run`, `_wait_reconnect`, `_consume_loop`, `_receive_messages`, and edge cases (`_handle_event` non-dict data, `_apply_device_state` non-dict payload)
- **`ConfigEntryAuthFailed` on auth errors**: `_safe_fetch` now re-raises `SinumAuthError` (was silently swallowed); `_async_update_data` wraps the fetch in a try/except and converts it to `ConfigEntryAuthFailed` — HA automatically shows a "Re-authenticate" persistent notification
- **Device registry cleanup**: `_cleanup_stale_entities` now also removes device cards from the device registry (not just entity registry entries) when a hub device disappears
- **Total: 1 498 tests** across 44 files

### Bug Fixes
- **README.pl.md**: fixed 4 broken links pointing to non-existent `docs/*.pl.md` files (now point to EN docs)

## [0.5.5] — 2026-06-26

### Quality — Code & Tests
- **CC zero-legacy**: all 19 previously exempted functions refactored to CC ≤ 4. `_LEGACY_ALLOWANCE = {}` — no exemptions remain.
  - `alarm_control_panel`: extracted `_format_alarm_inputs` helper
  - `binary_sensor`: extracted `_fan_coil_gear_active` helper
  - `camera`: extracted `_camera_base_attrs` + `_CAMERA_BASE_KEYS` constant
  - `cover`: extracted `_apply_restored_position`, `_apply_restored_tilt`, `_compare_target_current`, `_sbus_blind_features`, `_sbus_blind_device_info`
  - `light`: 13 new module-level helpers/constants (rgb detection, color mode, restore state, Lua command builders)
- **WebSocket edge tests** (+19 tests): PING dispatch, `source` field fallback, auth-fail `PermissionError`, reconnect exception handling, stop-event exit
- **Stale device cleanup**: coordinator tracks `removed_ids` per bus after each refresh; `__init__.py` registers a listener that removes entity registry entries for disappeared device IDs. Protects against accidental removal on API failures.
- **Stale cleanup tests** (+10 tests): `_stale_uid_prefixes`, `_is_stale_entity`, `_cleanup_stale_entities` coverage
- **Total: 1 481 tests** across 44 files (~8 s runtime)

### Documentation — Full Overhaul
- **README.md**: rewritten as a compact, scannable landing page with architecture diagram, entity table, tested hubs matrix, all docs linked
- **README.pl.md**: full Polish translation matching EN structure (previously incomplete)
- **docs/installation.md**: step-by-step guide with all setup screenshots, troubleshooting table, rollback instructions
- **docs/entities.md**: complete entity reference — all platforms, attributes, availability semantics, automation examples
- **docs/real-time.md**: WebSocket + MQTT transport guide with architecture diagrams and troubleshooting tables
- **docs/development.md**: developer guide — project structure, CC rules, adding new sensors/platforms/virtual types, test patterns, live hub debugging

## [0.3.9] — 2026-06-25

### Hardening — Onboarding & Connection Resilience
- **Host validation**: Config flow now rejects invalid host formats (e.g., URLs with path, query, or fragment).
- **Retry logic**: Connection probes during onboarding automatically retry on transient errors.
- **Fallback mode**: If hub info retrieval is temporarily unavailable after successful login, onboarding proceeds with a graceful fallback using hub name from host.
- **User-facing error messages**: New `invalid_host` error translation in EN/PL.
- **Test coverage**: Comprehensive test suite for failsafe/fallback paths and retry logic.

### Quality
- Live hardware validation: Both hubs (WTP, SBUS) verified ✅ — all key API endpoints responsive (200).
- 100% line coverage maintained across config_flow, API client, and retry helpers.
- All CI/Lint/CodeQL/HACS workflows passing.

## [0.3.8] — 2026-06-24

### Test Coverage
- `custom_components/sinum` reached 100% line coverage (`4071/4071`).
- Final missing branches were covered in setup/filtering and helper edge-case paths.

### Quality
- Full local validation passed: `1234 passed`.
- Release gate checks on main passed (`CI`, `Lint`, `CodeQL Security Analysis`, `HACS Validation`).

## [0.3.7] — 2026-06-24

### Quality
- Fixed Mypy compatibility issues in `climate.py`, `light.py`, and `switch.py` that were failing the CI `Lint` workflow.
- Re-validated locally with: `ruff check`, `ruff format --check`, `mypy custom_components/sinum --ignore-missing-imports --no-site-packages`, and full test suite (`1220 passed`).

## [0.3.6] — 2026-06-24

### Quality
- Fixed CI `Lint` workflow failures by applying repository-wide `ruff format` changes.
- Verified locally after formatting: `ruff format --check`, `ruff check`, and full test suite (`1220 passed`).

## [0.3.5] — 2026-06-24

### Hardware/API Validation
- Read-only hardware smoke check refreshed in `docs/hardware_smoke_latest.md`.
- Both hubs passed login and core API endpoint checks (`/api/v1/info`, `/api/v1/devices/wtp`, `/api/v1/devices/sbus`, `/api/v1/devices/virtual`).

### Quality
- Full test suite passed (`1220 passed`).
- API-focused test suite passed (`117 passed`).
- Global coverage remains at 99% total for `custom_components/sinum`.

## [0.3.4] — 2026-06-24

### Test Coverage
- `custom_components/sinum/cover.py`: raised to 100%.
- `custom_components/sinum/sensor.py`: raised to 100%.
- Overall integration test coverage reached 100% in the CI coverage profile.

### Quality
- Added targeted restore-path and thermal schedule tests to lock in edge-case behavior and prevent regressions.

## [0.3.3] — 2026-06-24

### Test Coverage
- `custom_components/sinum/__init__.py`: raised to 100%.
- `custom_components/sinum/coordinator.py`: raised to 100%.
- `custom_components/sinum/light.py`: raised to 100%.
- `custom_components/sinum/number.py`: raised to 100%.
- `custom_components/sinum/sensor_schedule.py`: raised to 100%.
- `custom_components/sinum/sensor_virtual.py`: raised to 100%.
- `custom_components/sinum/switch.py`: raised to 100%.

### Quality
- Finalized the integration test sweep so the remaining uncovered runtime modules are now at or near full coverage.

## [0.3.2] — 2026-06-24

### Added
- Complexity quality gate enabled in Ruff (`C901`, mccabe max-complexity = 8) to prevent high-complexity regressions.

### Changed
- Release Gate behavior on push: pending required workflows are now treated as non-blocking to avoid false failures immediately after push.

### Test Coverage
- `custom_components/sinum/api.py`: raised to 100%.
- `custom_components/sinum/config_flow.py`: raised to 99%.
- `custom_components/sinum/cover.py`: raised to 98%.
- `custom_components/sinum/light.py`: raised to 95%.
- `custom_components/sinum/sensor_virtual.py`: raised to 99%.

## [0.3.1] — 2026-06-24

### Fixed
- Cover regression fix: `SinumBlindCover` now preserves last known position/tilt when coordinator snapshot is temporarily missing.
- SBUS RGB regression fix: optimistic state after HS color command now stores `led_color` and correctly reflects switch to RGB mode.
- Post-release validation: hardware smoke check refreshed in `docs/hardware_smoke_latest.md`.

## [0.3.0] — 2026-06-24

### Added
- Release stabilization policy and rollback procedure documented in `README.md` (Etap 0).
- Hardware smoke automation script (`scripts/hardware_smoke_check.py`) for WTP/SBUS API reachability and endpoint checks.
- Release gate status checker (`scripts/check_release_gate.py`) to validate required workflow outcomes before release activities.
- CI quality dashboard generator (`scripts/ci_quality_dashboard.py`) and scheduled workflow (`quality-dashboard.yml`) for pass-rate and duration tracking.
- Regression tests for critical areas:
  - API auth refresh edge case (refresh token retention)
  - Cover fallback behavior when device snapshot disappears
  - Firmware response normalization contracts (wrapper variants)

### Changed
- Neutral community branding mode (Etap 2A):
  - removed vendor-specific icon mapping from `manifest.json`
  - replaced brand assets with neutral community icon set
- Project version bumped to `0.3.0`.

## [0.2.9] — 2026-06-24

### Added
- Legal hardening in project documentation:
  - explicit non-affiliation notice in `README.md`
  - trademark and compliance clauses in `LICENSE`
  - legal/conduct rules for contributors in `CONTRIBUTING.md`

### Changed
- Clarified project status as unofficial community integration across user-facing docs.

## [0.2.8] — 2026-06-24

### Important Legal & Support Disclaimer
- This is an **unofficial** Home Assistant integration.
- This integration is **not authorized, endorsed, maintained, or supported** by TECH Sterowniki.
- The plugin does **not originate from TECH Sterowniki** and is maintained independently by the community author.
- The integration only uses data available from the Sinum hub/central unit APIs to read and control devices.
- The author/maintainer provides the code **as-is** and takes **no liability** for any direct or indirect damages, losses, or disruptions caused by use of this code.
- Using this integration is at your own risk and responsibility.

### Added
- Brand assets: icon (icon.png, icon@2x.png) displayed in Home Assistant UI and HACS marketplace.
- Code ownership: `.github/CODEOWNERS` defines review responsibilities for critical paths.
- Quality monitoring: per-module coverage tracking via `scripts/validate_coverage_gates.py` (informational only).
- Automation workflows:
  - `hardware-nightly.yml`: nightly smoke tests on real hubs (requires self-hosted runner setup).
  - `test-stability.yml`: weekly test stability report (slowest tests, pass rate, flaky test detection).
- Security setup guide: `SECURITY_SETUP.md` documents all manual GitHub configuration steps.

### Changed
- CI workflow enhanced: integrated quality gate validation step (non-blocking, informational reporting).
- `pytest.ini`: added markers (`hardware`, `quality`, `smoke`, `slow`) for test categorization.
- `README.md`: added stability badge linking to test-stability workflow.

## [0.2.7] — 2026-06-24

### Changed
- CI quality gates strengthened: single-pass coverage report generation with `coverage.xml` and pip cache in `ci.yml`.
- `tests.yml` now runs **Functional Smoke Tests** (critical behavior paths) instead of duplicating the full suite.
- Hardware validation process formalized in `HARDWARE_TEST_PLAN.md` with a release checklist and explicit CC + smoke + manual hardware gate.
- `validate.yml` no longer skips HACS validation on push/PR due to repository visibility checks.
- Added a documented hardware smoke test result (2026-06-24) for WTP and SBUS hubs.
- `SECURITY.md` replaced template content with an actionable vulnerability handling policy for current release lines.
- `codeql.yml` now always executes CodeQL in public-repo mode (no soft skip fallback).

### Added
- New `dependency-review.yml` workflow for pull requests to detect risky dependency changes.
- Translation consistency tests (`test_translations_consistency.py`) to keep config/options/entity UI labels synchronized across `strings.json`, `en.json`, and `pl.json`.
- Additional functional tests for WTP-specific sensor types (`co2_sensor`, `pressure_sensor`, `iaq_sensor`, `aq_sensor`) and WTP `fan_coil_v2` climate setup path.

## [0.2.6] — 2026-06-24

### Changed
- **Repository rebranding**: canonical repository path updated to
  `zaba848/sinapse-sinum-integration-for-home-assistant`.
- **Project metadata**: integration manifest and Python project metadata version bumped to `0.2.6`.
- **Documentation links**: README installation and clone instructions now point to the new repository URL.
- **Contributor docs**: issue tracker links in `CONTRIBUTING.md` updated to the renamed repository.

## [0.2.5] — 2026-06-24

### Changed
- **`sensor_bus.py` split**: sensor descriptions (pure data) extracted to
  `sensor_bus_descriptions.py`; `sensor_bus.py` now contains only entity classes.
  Backward-compatible re-export keeps all existing imports unchanged.
- **`cover.py` RestoreEntity guard**: position/tilt properties now use `if self._device:`
  pattern (same as `light.py`) — when hub is online, live coordinator data is always
  authoritative and never falls back to stale restored values.
- **`SinumDeviceAvailableMixin`**: added `_device` property stub so mypy
  understands the contract; removed now-redundant `# type: ignore` comments.
- **`diagnostics.py`**: LoRa devices (`lora_devices`, `lora_count`) included in output.
- **Translations**: `reconfigure` step and `reconfigure_successful` abort synced to
  `en.json` and `pl.json` (were only in `strings.json`).

### Added
- **Device trigger tests** (`tests/test_device_trigger.py`): 16 tests covering all
  `async_get_triggers`, `async_attach_trigger`, and `async_validate_trigger_config` paths.
- **`mypy` clean**: all 24 source files pass `mypy --ignore-missing-imports` with 0 errors.

---

## [0.2.4] — 2026-06-24

### Added
- **`SinumDeviceAvailableMixin`** — all 28 entity classes now report `unavailable` immediately when
  the hub is offline or the device is missing from the coordinator snapshot.
- **`async_step_reconfigure`** in config flow — change hub IP or credentials without removing
  the integration; all entities and automations are preserved.
- **`async_migrate_entry`** — automatic data migration for older config entries (backfills
  `auth_mode` key missing from pre-0.2 entries).
- **`RestoreEntity`** for all cover and light classes — last-known position, tilt, brightness,
  and color survive a Home Assistant restart without waiting for the next hub poll.
- **`device_trigger.py`** — Sinum buttons appear as native device triggers in the HA automation
  editor ("A button was pressed").
- **`quality_scale: silver`** in `manifest.json`.
- GitHub issue templates (bug report, feature request), Dependabot weekly updates, CodeQL workflow.
- Config flow tests for reconfigure flow and `async_migrate_entry` (1020 tests total).
- LoRa devices included in `diagnostics.py` output (`lora_devices`, `lora_count`).
- `reconfigure` step translations in `en.json` and `pl.json`.

### Fixed
- `translations/en.json` and `pl.json` were missing `reconfigure` step and
  `reconfigure_successful` abort reason — now in sync with `strings.json`.

---

## [0.2.3] — 2026-06-22

### Fixed
- **SBUS button polling**: SBUS hub resets `action` field to `""` immediately after press —
  by the time the coordinator polls, the action type is gone. Press is now always detected via
  `buttons_count` increment. Event fires with `action=None` when action has already been reset;
  for real-time action type use the MQTT bridge.
- **hacs.json**: removed `"homeassistant"` key that caused HACS validation failure

### Added
- Brand assets (`custom_components/sinum/brand/icon.png`, `icon@2x.png`) for HACS v2 listing
- HACS GitHub Actions validation workflow (`.github/workflows/validate.yml`)

---

## [0.2.2] — 2026-06-23

### Fixed
- **Button event: consecutive same-type presses no longer missed** — `SinumButtonEvent` now also
  tracks `buttons_count` (hub-side cumulative counter). If `action` stays at e.g. `"single"` but
  the count increments, the event fires again. Previously a second single-press would be silently
  dropped if the hub didn't reset the `action` field between presses.

### Changed
- **Event entity payload** now includes `buttons_count` alongside `action`
- **README**: new "Event — Physical Buttons" section with action values, automation YAML examples,
  step-by-step MQTT setup guide for instant button response (< 1 s), comparison table

### Added
- 3 new tests for `buttons_count`-based event detection (990 total)

---

## [0.2.1] — 2026-06-23

### Fixed
- **API: robust JSON parsing** — new `_read_json()` helper replaces direct `resp.json()` calls;
  handles empty response body, non-JSON / HTML error pages, and body-read failures
  (`ClientPayloadError`) by raising `SinumConnectionError` with a clear message instead of crashing
- **Token refresh**: `_refresh_jwt()` returns `False` instead of raising when the refresh
  endpoint returns non-JSON, preventing an unhandled exception in the auth retry path
- **`content_length` guard** was unreliable when hub omits the `Content-Length` header;
  replaced with raw-byte read + empty check
- **`light.py` ruff E402**: `_LOGGER` moved after all imports

### Changed
- **Button backlights** (`button` RGB backlight channel) moved to `EntityCategory.CONFIG` —
  visible only in the device configuration page, not on the main dashboard
- **Temperature sensors returning 0.0 °C**: virtual thermostats and SBUS sensors without a
  physical probe now report `unknown` instead of `0.0` via `zero_is_unavailable` flag
- **RGB Controller — SBUS**: full color control via persistent Lua scenes (`_ha_rgb_sbus_{id}`);
  REST PATCH replaced for color and brightness to avoid hub read-only field errors
- **Tests expanded**: 880 → 987 tests; 5 new `TestReadJsonErrorHandling` tests added
- **README** rewritten with architecture diagram, entity reference, dev guide,
  Lua integration examples, and "Adding New Device Types" walkthrough

---

## [0.2.0] — 2026-06-17

### Added
- **Event entity** for button devices (`button_press`) — real-time automations without polling state
- New SBUS and virtual device types: `button`, `valve_pump`, `common_valve`, `analog_output`, `pulse_width_modulation`, `heat_pump_manager`
- Thermal schedule sensors: target/fallback temperature, active period, association count
- `SinumHeatPumpManagerClimate` — heat pump manager climate entity with heating/cooling/auto modes
- Hub connectivity binary sensors and firmware update entities for parent devices
- Coordinator bulk-fetch fallback: preserves cached device data during hub outages
- MQTT bridge v0.8.0: full device coverage for all supported types

### Changed
- Button `last_action` sensor is now disabled by default (use the new event entity for automations)
- MQTT bridge `OPTIONAL_FIELDS` expanded to cover all new device types
- Improved defensive coding in cover, switch, light, sensor entities

### Fixed
- Coordinator flood-log: 400+ WARNINGs on hub outage reduced to single DEBUG message
- Unused imports removed from `climate.py`, `light.py`, `cover.py`

---

## [0.1.0] — 2026-05-01

### Added
- Initial release supporting Sinum EH-01 hub (firmware 1.24.0-alpha)
- Local REST polling integration (configurable interval, default 30 s)
- Optional MQTT real-time transport via Lua bridge script
- Supported platforms: `climate`, `sensor`, `binary_sensor`, `switch`, `cover`, `light`, `button`, `number`, `update`, `alarm_control_panel`
- Two authentication modes: API token (recommended) and username + password (JWT with auto-refresh)
- Multi-language support: English (EN) and Polish (PL)
- HACS custom repository support
- Tested on two live hubs (firmware 1.24.0-alpha.3)
