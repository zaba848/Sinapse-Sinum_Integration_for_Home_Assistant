# AGENTS.md

Guide for AI coding agents (Claude Code, Codex, Cursor and others) working in this repository.
Humans: see [CONTRIBUTING.md](CONTRIBUTING.md) and [docs/development.md](docs/development.md).
Commands below were run on the current tree; if one stops working, fix this file.

## What this repo is

`custom_components/sinum/` is a HACS custom integration (domain `sinum`) that connects Home
Assistant to TECH Sterowniki **Sinum** hubs over the hub's local REST + WebSocket API
(`iot_class: local_push`). Not an official TECH product (see Legal in CONTRIBUTING.md).
`lua_scripts/` holds Lua that runs *on the hub* (MQTT bridge, optional HTTP endpoint, and the Home Assistant
bridge custom device that the integration itself installs, see `docs/bridge.md`).
The integration version lives in `manifest.json`; `CHANGELOG.md` `[Unreleased]` is the next release.

## Ground rules

- **Public repo.** Never put into any tracked file, commit, PR, issue, log, fixture or doc: tokens,
  JWTs, passwords, alarm PINs, or private-range IP addresses of real hubs. `tests/test_public_artifact_sanitization.py`
  fails on private IPs and JWTs in root `*.md`, `docs/*.md`, `scripts/*.py` and workflow files. Use
  placeholders (`<hub-ip>`). `.claude/`, `.cursor/`, `.vscode/`, `.env*`, `docs/reference/` are git-ignored
  local space; still keep secrets out of them where you can.
- **Secrets come from the environment or a git-ignored local file, never from a command line.** Scripts
  here already read `SINUM_*` variables; follow that.
- **Real hubs: read-only unless the maintainer asked for writes in this conversation.** When writes are
  allowed: use a test hub, read the state back through the raw API, restore the original state, and use a
  throw-away object (for alarms: a temporary virtual alarm system you create with your own PIN and delete).
  Never upload Lua to a hub on your own. (The integration installs its bridge device on every hub it
  sets up, so a live test of it is such a write: lab board only, delete the device afterwards.)
- **Ask before anything outward-facing or hard to reverse:** pushing `main`, tags, GitHub Releases, merging,
  messages to TECH Sterowniki or customers (write a draft, the maintainer sends it).
- Work on a branch and open a PR into `main` (rebase-merge). The repository ruleset rejects every update to an
  existing remote branch (GH013, "Changes must be made through a pull request"), not only a force-push: only
  creating a new branch is accepted. So push a branch once, when it is finished; a rebase or a fix-up after that
  goes to a new branch name and a new PR, and the old PR is closed as superseded. The ruleset also rejects deleting a
  remote branch: leave merged branches alone, the maintainer deletes them in batches (first on 2026-12-11). One
  feature or fix per PR; each PR adds its entry to `CHANGELOG.md` `[Unreleased]`. When two PRs conflict on the
  changelog, keep both entries.
- The maintainer talks in Polish; answer in the language the user writes in. Code, comments, docs,
  commits and PRs stay English. README, installation, development, entities and real-time docs also have
  `.pl.md` twins: change both.
- Do not bypass hooks (`--no-verify`), and run ruff/format only on the files you touched (a blanket
  `ruff --fix tests/` once rewrote unrelated files).

## Setup and commands

Home Assistant 2026.x needs **Python 3.13+** (CI uses 3.13). `pyproject.toml` still says 3.9 for ruff;
ignore that. A leftover `.venv` with an older Python or without `homeassistant` is useless: make a fresh one.

```bash
python3.13 -m venv .venv && source .venv/bin/activate
pip install -r requirements-dev.txt     # pins pytest-homeassistant-custom-component, which pins HA, pytest, aiohttp
```

| Task | Command |
| --- | --- |
| All tests (~2650, ~25 s) | `python -m pytest tests/ -q` |
| One file / one test | `python -m pytest tests/test_climate.py -q` / `python -m pytest tests/test_climate.py::test_name -q` / `-k "expr"` |
| CI coverage gate | `python -m pytest tests/ -q --cov=custom_components/sinum --cov-report=xml:coverage.xml --cov-fail-under=100` |
| Per-module coverage gate | `python scripts/validate_coverage_gates.py` (reads `coverage.xml` from the line above) |
| Lint / format check | `ruff check custom_components/` and `ruff format --check custom_components/` |
| Types | `mypy custom_components/sinum/ --ignore-missing-imports --no-site-packages` |
| Complexity gate | `python -m pytest tests/test_code_quality.py -q` |
| Release metadata | `python -m pytest tests/test_release_metadata.py -q` |

- `pytest.ini`: `asyncio_mode = auto`, markers `hardware`, `quality`, `smoke`, `slow`. No `pytest-randomly`.
- Tool versions are pinned in `requirements-dev.txt` (ruff 0.16.10, mypy 2.4.0); a package-manager `ruff`
  can be older and disagree. Prefer the venv's.
- Skips are normal: the live-hardware suite, and `tests/test_lua_scripts_runtime.py` when `lupa` is not
  installed (`requirements-dev.txt` lists it, some local environments lack it). A skip is not a pass for a Lua
  change: run that file where `lupa` imports.
- **CI requires 100 % line coverage**, globally and per critical module. New code needs tests for every
  line; `# pragma: no cover` is used only on `TYPE_CHECKING` imports. Check coverage before you push.
  Radon rates a class as the mean of its methods plus one: a mixin with a single CC-4 method fails the gate.
- **Cyclomatic complexity of every function in `custom_components/sinum/*.py` must be <= 4** (radon, enforced
  by `tests/test_code_quality.py`; `_LEGACY_ALLOWANCE` is empty, do not add to it). `if`/`elif`, loops,
  `except`, `and`/`or`, ternaries and comprehension conditions each count. This is why the package is many
  small `_*_helpers.py` modules: extract a module-level helper instead of nesting. Ruff's own C901 limit (8) is
  a separate, looser check.
- Style: full type annotations, `from __future__ import annotations`, `CoordinatorEntity`-style `_attr_*`
  attributes, defensive `dict.get()` on hub payloads, constants in `const.py` (no magic strings), comments
  only for a non-obvious *why*.

## Architecture (the part that needs several files to see)

**Data flow.** `__init__.async_setup_entry` builds a `SinumClient` (`api.py` + mixins `_api_devices.py`,
`_api_scene.py`, `_api_energy.py`; aiohttp with `verify_ssl=False`, static API token or JWT with refresh on
401) and a `SinumCoordinator` (`coordinator.py`, a `DataUpdateCoordinator`, 30 s poll by default). The coordinator
keeps one dict per bus, keyed by device id: `virtual_devices`, `wtp_devices`, `sbus_devices`, `lora_devices`,
`slink_devices`, `cdm_devices`, `ocpp_devices`, `modbus_devices`, `video_devices`, plus rooms, floors,
scenes, schedules, variables, hub info. It is stored as `entry.runtime_data`. Platform files build entities
from those stores; entities read through `SinumDeviceAvailableMixin._device`, so a device that disappears
from the store goes `unavailable` and stale entity/device registry entries are cleaned up (`lifecycle.py`).

**`_bus_registry.py` is the single source of truth for buses** (`BUS_REGISTRY`: store attribute, getters,
whether the bus is room-classified, whether removals are tracked, whether it has commands). A new bus is a new
`BusSpec` plus its path constants in `const.py`, getters in `_api_devices.py`, and its class prefix in
`_websocket_helpers._WS_CLASS_PREFIXES`. REST paths use hyphens (`custom-device-module`), websocket classes and
store names use underscores (`_url_bus` converts).

**Real time.** REST polling always runs as the reconcile path. On top of it: the WebSocket bridge
(`websocket.py`, on by default, `/api/v1/ws`; a frame is an array of events, `device_state_changed` carries
a `details` key plus `payload`, and only that field is patched into the store before
`coordinator.async_set_pushed_data`; reconnect backoff 5 s to 60 s, full refresh after reconnect), and the
legacy MQTT bridge (`mqtt.py`, fed by `lua_scripts/mqtt_bridge.lua`, rendered by `lua_mqtt_bridge.py` and
installed with the `upload_mqtt_bridge` service). Bridge lifecycle is in `lifecycle.py`. Push paths publish with
`async_set_pushed_data`, never `async_set_updated_data`: Home Assistant's method re-arms the poll timer, so a
hub that sends events more often than the scan interval would never get its REST refresh. A refresh swaps in the
stores it read, which can be older than a frame handled meanwhile, so a push path also reports what it patched with
`coordinator.note_push(bus, id, fields)` and the refresh applies it again after the swap; a new push source that
skips it gets reverted by the next poll.

**The Home Assistant bridge** (`bridge.py`, `_bridge_model.py`, `_bridge_commands.py`, `_websocket_bridge.py`,
`sensor_bridge.py`, `event_bridge.py`, `services_bridge.py`) is a custom device the integration creates on the hub,
found by `integration_uid` and updated in place by `integration_version`. Its Lua lives twice: embedded in
`lua_ha_bridge.py` (HACS ships only `custom_components/`) and in `lua_scripts/ha_bridge_device.lua`; a test keeps
them equal, and `tests/test_lua_ha_bridge_runtime.py` runs it under `lupa`. HA to hub goes through device commands
(`command/notify`, `command/call`, one JSON string), hub to HA through the text element `event`, whose changes arrive
as `custom_device_element_state_changed` frames. The hub answers a command before the Lua has run: the outcome is in
the `status` element. A unit test that mocks the coordinator must set `bridge_device_id = None` unless it is about the
bridge, or the bridge entities and the bridge routing of notifications switch on.

**Entities are split by platform *and* bus** (`switch.py` + `switch_bus.py` + `switch_ocpp.py`,
`cover_wtp.py`, `cover_sbus.py`, `cover_cdm.py`, ...). Sensors are data-driven: `SinumSensorDescription`
rows (`sensor_bus_descriptions.py`, `sensor_cdm_descriptions.py`, `sensor_modbus_descriptions.py`) say
which payload key, scale and device class make a sensor; adding a sensor on an existing bus is usually one row.
Unique ids start with the config entry id and then name the bus and device id (look at the platform you
touch for the exact shape, and never change an existing one: that orphans the user's entities). With more than one hub configured, device names get the
hub name as prefix (`hub_prefixed_name`); with one hub they do not. A sensor without a `translation_key` gets
the generic device-class name, so two of them on one device collide: give each a key and add it to
`strings.json`, `translations/en.json` and `translations/pl.json` (`tests/test_translations_consistency.py`).

**Writes.** Use the documented command endpoint where there is one:
`client.command_device(bus, id, "set_color", {...})` -> `POST /devices/<bus>/<id>/command/<command>`
(falls back to the old PATCH body only on 404). Otherwise `patch_<bus>_device`. Errors map to
`SinumConnectionError` (network, bus busy 408, retried once), `SinumAuthError` (raises `ConfigEntryAuthFailed`,
starts re-auth) and `SinumNotSupportedError` (404: endpoint absent on this hub; optional fetches tolerate it).

## Hub behaviour that unit tests cannot catch

A mocked client accepts anything. These came from real hubs (firmware 1.26.0, API 1.4 to 1.26); details are in
`CHANGELOG.md`.

- PATCH of an unknown key is a silent no-op: HTTP 304, `SinumClient` returns `{}`, Home Assistant shows no
  error. A read-only key gives HTTP 422. After any new write, read the device back from the hub.
- A virtual alarm system answers `arm`/`disarm` with 200 for any PIN and leaves the zone unchanged; compare the
  zone afterwards. Zone status `exit_time` means arming, not disarmed.
- `/parent-devices` ids are unique only within a class: match class and id.
- Value limits seen as 422: dimmer `target_level` 1 to 100; backlight brightness only in `fixed` mode; WTP
  `fan_coil_v2` accepts only its `available_work_modes`; heat pump manager target goes to the key of the
  active work mode.
- Not everything in the API spec exists on every board. Types verified only from the spec are marked as such in
  `CHANGELOG.md` and the README; keep that honest when you add more.

## Testing patterns

- `tests/conftest.py` `mock_client` is `create_autospec(SinumClient)` loaded from
  `tests/fixtures/sinum_devices.json`. A new client method that setup awaits needs an explicit
  `AsyncMock(return_value=...)` there, or setup breaks with "object can't be awaited".
- `tests/test_full_platform_setup.py` boots a real `hass` and checks the entity registry; it finds crashes that
  per-platform tests miss. `tests/test_config_flow_serialization.py` serialises the flow schemas (a validator
  function inside a schema once made the options dialog return HTTP 500 while the step tests passed).
- Entity tests call HA services the way HA does (`async_turn_on(percentage, preset_mode)` is positional):
  calling the entity method by keyword once hid a `TypeError`.
- New device type minimum: constant, entity, fixture entry, at least three tests (creation, state, write),
  translations, `docs/entities.md` and `.pl.md`, `docs/api_coverage.md`, `OPTIONAL_FIELDS` in `mqtt_bridge.lua`
  when the MQTT bridge should carry the new fields, and the changelog line.

## Debugging

- HA logs: `logger: logs: custom_components.sinum: debug`. Diagnostics download (Settings -> Devices & services ->
  Sinum -> Download diagnostics) redacts credentials and includes per-bus counts, performance counters and
  WebSocket connect/reconnect counts: ask users for it first.
- Hub reachable? `curl http://<hub>/api/v1/info` is public. Everything else needs `Authorization: Bearer <token>`;
  read the token from an environment variable inside a script rather than typing it. Compare the
  coordinator store with `GET /api/v1/devices/<bus>/<id>`.
- Symptoms: entry in `setup_retry` / "Cannot reach hub" = network or token, check with the curl above;
  entities all `unavailable` = hub unreachable or device gone from the store; write "works" but nothing changes
  = HTTP 304 ignored key; 422 = read-only key or out-of-range value; 408 = hub bus busy.
- Read-only survey of real hubs: `SINUM_SMOKE_HUBS="LABEL=http://<host>,..." python scripts/hardware_smoke_check.py`
  (tokens as `SINUM_<LABEL>_TOKEN` or `SINUM_API_TOKEN`, else username/password). It rewrites
  `docs/hardware_smoke_latest.md`: check the diff for addresses before committing.
- Other hardware tools: `tests/hardware_in_loop/hil_smoke.py`, `hil_api_coverage.py`, `hil_websocket.py`
  (standalone, `--host` and `--token`), `scripts/validate_api_writes.py` (writes with rollback; alarm part needs
  `SINUM_ALARM_TEST_PIN`). Phases and expected output: "Hardware Testing Workflow" in `docs/development.md`.
- **Live end-to-end suite** (real HA core + this integration + a real hub, writes and restores state):
  `tests/hardware_in_loop/test_ha_end_to_end.py`, opt-in via `SINUM_HIL_HOST` and `SINUM_HIL_TOKEN`, plus
  `SINUM_HIL_<KIND>=<device id>` per scenario (list in the file's docstring; unset ids skip). Run it with
  `python -m pytest tests/hardware_in_loop/test_ha_end_to_end.py -s`. Do not put `_live_` in a test file name:
  `.gitignore` drops `*_live_*.py`, `test_live_*.py` and `diagnose_*.py`.
- Hub API docs: <https://apidocs.sinum.tech/> (REST and WebSocket), <https://luadocs.sinum.tech/> (Lua).

## Installing and deploying

- Users: HACS custom repository or copy `custom_components/sinum` into `/config/custom_components/`, restart,
  add **Sinum** under Devices & services with a hub token (see `docs/installation.md`). Rollback: put the previous
  release ZIP back.
- To a development Home Assistant: `./deploy_to_ha.sh <ha-ip> [ssh-port]` (scp as root) or `scripts/deploy_rpi.sh`
  (tar over SSH; password in `SINUM_SSH_PASS`, optional `HA_HOST`, `HA_USER`, `HA_TOKEN` for the restart call).
  Both ship **the working tree as it is**: check out the tag or `origin/main` you mean to test first, then confirm
  with the manifest version the script prints, and restart HA.
- `deploy_lua_to_hub.sh` only checks the hub connection and prints manual upload steps for `mqtt_bridge.lua`.

## Releasing (only when the maintainer says so)

The maintainer prefers small, frequent releases: release what is verified on `main`, ship the next feature in its
own release. New buses or entity types are a minor bump, fixes a patch; ask which one.

1. Bump `manifest.json` and `pyproject.toml`, both README version badges (`-X.Y.Z-blue.svg`), turn
   `[Unreleased]` into `## [X.Y.Z] — date` in `CHANGELOG.md`; `SECURITY.md` must mention `major.minor.x`.
   `tests/test_release_metadata.py` enforces all of it.
2. Full suite with `--cov-fail-under=100`, `validate_coverage_gates.py`, ruff, mypy, on the pinned HA and, as
   the maintainer does, on a newer `pytest-homeassistant-custom-component` too.
3. `GITHUB_TOKEN=$(gh auth token) python scripts/check_release_gate.py`: `CI`, `CodeQL` and `Lint` must be green on
   `main`. `HACS Validation` is red on purpose (the proprietary licence cannot pass its SPDX check) and does not block.
4. Annotated tag `vX.Y.Z`, push it. `.github/workflows/release.yml` zips `custom_components/sinum` into
   `sinum.zip` and publishes the GitHub Release; its generated notes are PR titles, so replace them with the
   changelog section.
5. Deploy the tag to the maintainer's Home Assistant and confirm manifest version, entity count and no repairs.
