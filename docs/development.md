# Development Guide — Sinapse / Sinum Integration

**[← Back to README](../README.md)** · **[Polski](development.pl.md)**

> Using an AI coding agent? [AGENTS.md](../AGENTS.md) in the repo root is its guide: ground rules, verified commands, architecture, hub quirks, debugging, deployment and releases.

---

## Contents

- [Project Structure](#project-structure)
- [Development Setup](#development-setup)
- [Running Tests](#running-tests)
- [Code Quality Gates](#code-quality-gates)
- [Key Internals](#key-internals)
- [Adding a New Sensor](#adding-a-new-sensor)
- [Adding a New Entity Platform](#adding-a-new-entity-platform)
- [Adding a New Virtual Device Type](#adding-a-new-virtual-device-type)
- [Writing Tests](#writing-tests)
- [Hardware Testing Workflow](#hardware-testing-workflow)
- [Debugging on a Live Hub](#debugging-on-a-live-hub)
- [Contributing](#contributing)

---

## Project Structure

```
custom_components/sinum/
  ├── __init__.py              Entry point: setup, reload, unload, HA services
  ├── api.py                   REST client (SinumClient, error types)
  ├── coordinator.py           DataUpdateCoordinator — polls all buses in parallel
  ├── config_flow.py           UI setup + re-auth + options flow
  ├── const.py                 All constants: API paths, device types, defaults
  │
  ├── climate.py               Thermostats, fan coils, regulators, heat pump manager
  ├── sensor.py                Sensor platform entry point
  ├── sensor_bus.py            WTP / SBUS / LoRa sensor entity classes
  ├── sensor_bus_descriptions.py  SensorDescription data + WTP/SBUS/LoRa tuples
  ├── sensor_virtual.py        Virtual thermostat sensors, output group diagnostics
  ├── sensor_weather.py        Hub weather sensors
  ├── sensor_energy_center.py  Energy Center and energy summary sensors
  ├── sensor_automation.py     Automation status sensors
  ├── sensor_hub.py            Hub diagnostic sensors: uptime, firmware, Wi-Fi
  ├── sensor_schedule.py       Thermal schedule sensors
  ├── binary_sensor.py         Binary sensor platform entry point
  ├── binary_sensor_bus.py     WTP / SBUS / LoRa / custom device module binary sensors
  ├── binary_sensor_bus_descriptions.py  Their descriptions: flood, motion, opening, valve state
  ├── binary_sensor_parent.py  Parent device connectivity and problem sensors
  ├── switch.py                Relays, wicket, valve_pump, common_valve
  ├── cover.py                 Blind controllers, gates
  ├── light.py                 Dimmers, RGB (virtual + WTP + SBUS)
  ├── button.py                Sinum scenes as HA button entities
  ├── event.py                 Physical button press events
  ├── number.py                Lua variables + SBUS analog output
  ├── camera.py                IP/ONVIF cameras via hub snapshot proxy
  ├── notify.py                send_notification → hub push notification
  ├── update.py                Parent device firmware tracker
  ├── alarm_control_panel.py   Alarm system
  ├── websocket.py             WebSocket real-time transport (SinumWebSocketBridge)
  ├── mqtt.py                  MQTT legacy bridge transport
  ├── diagnostics.py           HA diagnostics (redacts credentials)
  │
  ├── services.yaml            HA service schemas
  ├── strings.json             UI strings (EN)
  └── translations/
      ├── en.json
      └── pl.json

lua_scripts/
  ├── ha_bridge_device.lua     Home Assistant bridge, a custom device the integration installs (a test keeps it equal to lua_ha_bridge.py)
  ├── mqtt_bridge.lua          MQTT bridge Lua script v0.8.3 — upload to hub
  └── sinapse_api.lua          Optional HTTP diagnostics endpoint on hub

tests/
  ├── conftest.py              pytest fixtures (hass, make_response, etc.)
  ├── fixtures/
  │   └── sinum_devices.json   Sample hub API payloads used across tests
  ├── test_code_quality.py     CC gate — all functions must have CC ≤ 4
  ├── hardware_in_loop/        HIL scripts for live hub smoke testing
  └── test_*.py                2600+ passing tests across all platforms and device types
```

---

## Development Setup

```bash
git clone https://github.com/zaba848/sinapse-sinum-integration-for-home-assistant
cd sinapse-sinum-integration-for-home-assistant
python3 -m venv venv
source venv/bin/activate
pip install -r requirements-dev.txt
```

The integration uses Python 3.12+. All type annotations are required. No magic strings — add constants to `const.py`.

---

## Running Tests

```bash
# Full suite (~8 s)
pytest tests/

# Single file, verbose
pytest -v tests/test_api.py

# Coverage report
pytest --cov=custom_components/sinum tests/

# Cyclomatic complexity gate
pytest tests/test_code_quality.py -v
```

Test statistics: **2600+ passing tests, 25 skipped (20 live end-to-end tests without a hub, 5 write tests without `SINUM_WRITE_TESTS=1`), 90+ test files**, ~25 s runtime. All non-hardware tests must pass before merging.

Skip markers:
- live-write tests in `tests/test_api_endpoint_write.py` are skipped unless `SINUM_WRITE_TESTS=1` and live credentials are provided
- in `tests/hardware_in_loop/`, the `hil_*.py` files are standalone Python scripts, not pytest modules; `test_ha_end_to_end.py` is a pytest module whose 20 live end-to-end tests are skipped unless `SINUM_HIL_HOST` and `SINUM_HIL_TOKEN` are set

---

## Code Quality Gates

All pull requests must pass:

| Gate | Tool | Requirement |
|---|---|---|
| Lint | `ruff check` | Zero errors |
| Format | `ruff format` | No diffs |
| Types | `mypy` | Zero errors |
| Cyclomatic complexity | `radon` via `tests/test_code_quality.py` | All functions CC ≤ 4 |
| Tests | `pytest` | All 2600+ non-hardware tests pass |
| HACS | hacs-action | Valid `hacs.json` and manifest |

```bash
ruff check custom_components/        # lint
ruff format custom_components/       # auto-format
mypy custom_components/sinum/ --ignore-missing-imports --no-site-packages
pytest tests/test_code_quality.py    # CC gate
```

### CC ≤ 4 rule

Every function in `custom_components/sinum/` must have cyclomatic complexity ≤ 4. This is enforced by `tests/test_code_quality.py` (uses `radon`). The `_LEGACY_ALLOWANCE` dict is empty — there are no exemptions.

When adding code that would exceed CC 4, extract into focused helper functions at module level.

Things that add +1 to CC in radon:
- `if` / `elif` / `else`
- `for` / `while`
- `try` / `except`
- `and` / `or`
- ternary expression (`x if cond else y`)
- `any()` / `all()` with generator expressions
- List comprehensions with conditions

---

## Key Internals

### `SinumClient` (`api.py`)

Async HTTP client. One instance per coordinator entry.

- **Auth**: static `api_token` header, or JWT with `_refresh_jwt()` on 401
- **Retry**: one automatic retry on HTTP 408 (bus busy), after 1 s sleep
- **Error types**: `SinumConnectionError` (network/timeout/JSON), `SinumAuthError` (credentials), `SinumNotSupportedError` (404 — endpoint not on this hub)
- **`_read_json()`**: reads raw bytes, handles empty body, raises `SinumConnectionError` on non-JSON

### `SinumCoordinator` (`coordinator.py`)

Extends `DataUpdateCoordinator`. On each poll:

1. Fetches rooms (device ID lists + room metadata)
2. Fetches all bus device collections in parallel (`asyncio.gather`)
3. On bulk API failure: falls back to previous dict (entities stay alive)
4. On per-device failure: logs warning, keeps old value for that device
5. Injects room name, floor name, and parent hardware model into each device dict
6. Computes `removed_ids` (devices gone since last poll) for entity registry cleanup

### `SinumSensorDescription` (`sensor_bus_descriptions.py`)

Dataclass extending `SensorEntityDescription`. Extra fields:

| Field | Type | Purpose |
|---|---|---|
| `source` | `str` | Bus: `"wtp"`, `"sbus"`, `"lora"` |
| `api_key` | `str` | Key in the raw device dict |
| `scale` | `float` | Raw value multiplier (e.g. `0.1` for °C×10) |
| `is_text` | `bool` | Return the raw value as text instead of numeric scaling |
| `zero_is_unavailable` | `bool` | Return `None` instead of `0.0` when raw value is zero |

### Entity availability

All Sinum entities extend `SinumDeviceAvailableMixin`:

```python
@property
def available(self) -> bool:
    return bool(self._device)
```

`self._device` returns the device dict from the coordinator (`coordinator.wtp_devices.get(id, {})`). An empty dict is falsy — entities go `unavailable` when the device is not in the latest coordinator data.

---

## Adding a New Sensor

### Sensor on an existing bus (WTP / SBUS / LoRa)

Add a `SinumSensorDescription` entry to the relevant tuple in `sensor_bus_descriptions.py`:

```python
# In WTP_SENSORS tuple
SinumSensorDescription(
    key="pm2_5",                           # unique key within this device type
    api_key="pm2_5",                       # field name in raw hub JSON
    source="wtp",
    device_class=SensorDeviceClass.PM25,
    state_class=SensorStateClass.MEASUREMENT,
    native_unit_of_measurement="µg/m³",
    scale=1.0,
    suggested_display_precision=0,
    # zero_is_unavailable=True,            # set if 0 means "no sensor attached"
),
```

No other changes needed — `sensor.py` imports the tuples and creates entities automatically.

### Sensor for a new device type

Bus sensors are created from payload keys, not from the device type: add `SinumSensorDescription` entries as above, and `sensor.py` creates an entity when the field is present in the device payload. Add a type constant to `const.py` only when code has to branch on the type, as `sensor.py` does for regulators and buttons:

```python
WTYPE_TEMPERATURE_REGULATOR = "temperature_regulator"
```

`tests/test_constants_in_use.py` fails on a constant that nothing reads.

---

## Adding a New Entity Platform

1. Create `custom_components/sinum/myplatform.py`
2. Define an entity class extending the appropriate HA base:

```python
from homeassistant.components.switch import SwitchEntity
from .coordinator import SinumCoordinator

class MySinumEntity(SwitchEntity):
    _attr_has_entity_name = True

    def __init__(self, coordinator: SinumCoordinator, device_id: int, entry_id: str) -> None:
        self._coordinator = coordinator
        self._device_id = device_id
        self._attr_unique_id = f"{entry_id}_wtp_{device_id}_myplatform"

    @property
    def _device(self) -> dict:
        return self._coordinator.wtp_devices.get(self._device_id, {})

    @property
    def available(self) -> bool:
        return bool(self._device)

    @property
    def is_on(self) -> bool:
        return bool(self._device.get("state"))

    async def async_turn_on(self, **kwargs):
        await self._coordinator.client.patch_wtp_device(self._device_id, {"state": True})
        self._coordinator.wtp_devices[self._device_id]["state"] = True
        self.async_write_ha_state()

    async def async_turn_off(self, **kwargs):
        await self._coordinator.client.patch_wtp_device(self._device_id, {"state": False})
        self._coordinator.wtp_devices[self._device_id]["state"] = False
        self.async_write_ha_state()
```

3. Add `async_setup_entry`:

```python
async def async_setup_entry(hass, entry, async_add_entities):
    coordinator = entry.runtime_data
    entities = [
        MySinumEntity(coordinator, device_id, entry.entry_id)
        for device_id, device in coordinator.wtp_devices.items()
        if device.get("type") == "my_device_type"
    ]
    async_add_entities(entities)
```

4. Add the platform to `PLATFORMS` in `__init__.py`:

```python
from homeassistant.const import Platform

PLATFORMS: list[Platform] = [
    ...,
    Platform.SWITCH,   # already there — just add your new one
]
```

---

## Adding a New Virtual Device Type

Virtual devices live in `coordinator.virtual_devices`. Filter by `device.get("type")`:

```python
entities = [
    MyVirtualEntity(coordinator, device_id, entry.entry_id)
    for device_id, device in coordinator.virtual_devices.items()
    if device.get("type") == "my_virtual_type"
]
```

Write changes via `coordinator.client.patch_virtual_device(id, payload)`.

Add the type constant to `const.py`:

```python
VTYPE_MY_VIRTUAL_TYPE = "my_virtual_type"
```

---

## Writing Tests

All tests live in `tests/test_*.py`. Use the `make_response()` helper to mock hub HTTP responses:

```python
from unittest.mock import AsyncMock, MagicMock
import json

def make_response(status: int, data: object = None) -> MagicMock:
    resp = MagicMock()
    resp.status = status
    _data = data if data is not None else {}
    resp.read = AsyncMock(return_value=json.dumps(_data).encode())
    return resp
```

Mock the coordinator for entity tests:

```python
def _make_coordinator(virtual=None, wtp=None, sbus=None):
    c = MagicMock()
    c.virtual_devices = virtual or {}
    c.wtp_devices = wtp or {}
    c.sbus_devices = sbus or {}
    c.client = MagicMock()
    c.client.patch_virtual_device = AsyncMock(return_value={})
    c.client.patch_wtp_device = AsyncMock(return_value={})
    return c
```

Test structure requirements:
- Every new device type: at minimum 3 tests (entity creation, state reading, write command)
- Every new platform: test `async_setup_entry`, entity properties, and write actions
- Every error path: test that `HomeAssistantError` is raised with a meaningful message

Add fixture data to `tests/fixtures/sinum_devices.json` for complex device payloads shared across tests.

---

## Hardware Testing Workflow

All releases must be validated on real hubs before deployment to production. The workflow uses 5 known production hubs with known inventory.

### Pre-Release (Local PC)

All local quality gates must pass before pushing to GitHub:

```bash
# Unit tests (no hardware needed)
python3 -m pytest -q

# Code quality (CC <= 4, ruff, mypy)
python3 -m pytest -q tests/test_code_quality.py
ruff check custom_components/
mypy custom_components/sinum/ --ignore-missing-imports --no-site-packages

# No credentials in commits
git diff --cached | grep -iE "password|token|secret" && echo "❌ FAIL" || echo "✓ PASS"
```

### Post-Release (5 Live Hubs)

#### Phase 1: Read-Only Smoke Test

No writes to the hubs. Tests that endpoints are reachable and payloads are parseable, and rewrites `docs/hardware_smoke_latest.md` (check the diff for addresses before you commit it). Every hub needs credentials, or it fails: a token from `SINUM_<LABEL>_TOKEN` (for example `SINUM_WTP_TOKEN`) or `SINUM_API_TOKEN`, else a password login with `SINUM_<LABEL>_PASSWORD` or `SINUM_PASSWORD` (user from `SINUM_<LABEL>_USERNAME` or `SINUM_USERNAME`, default `admin`). Set them in the environment, for example from a git-ignored `.env` file.

```bash
export SINUM_SMOKE_HUBS="WTP=http://<hub-ip-1>,SBUS=http://<hub-ip-2>,VIDEO=http://<hub-ip-3>,KLIMAK=http://<hub-ip-4>,SBUS2=http://<hub-ip-5>"
python3 scripts/hardware_smoke_check.py
```

**Expected output**:
```
[2026-07-01T12:00:00] WTP: 30 virtual, 254 WTP, 8 SBUS, 2 SLINK, 1 alarm ✓
[2026-07-01T12:00:05] SBUS: 171 virtual, 35 WTP, 436 SBUS, 1 Modbus, 3 alarms ✓
[2026-07-01T12:00:10] VIDEO: 6 virtual, 21 WTP, 77 SBUS, 1 Modbus, 6 video ✓
[2026-07-01T12:00:15] KLIMAK: 13 virtual, 41 WTP, 25 SBUS, 5 Modbus ✓
[2026-07-01T12:00:20] SBUS2: 29 virtual, 50 WTP, 191 SBUS, 2 SLINK, 3 Modbus, 16 alarms ✓

Smoke results: 5/5 hubs PASS
```

#### Phase 2: API Coverage & Device-Level Validation

Tests all endpoints for proper response codes, field presence, and type correctness. No writes. Takes the host and a token as arguments.

```bash
python3 tests/hardware_in_loop/hil_api_coverage.py --host <hub-ip> --token "$SINUM_API_TOKEN"
```

#### Phase 3: Write Validation (Writes and Restores)

Writes to one hub and restores every value it changed; use a test hub. Logs in as `admin` with a password (`--host` and `--password`, or `SINUM_HOST` and `SINUM_PASSWORD`); it does not take a token.

```bash
export SINUM_HOST="<hub-ip>"    # SINUM_PASSWORD comes from your environment
python3 scripts/validate_api_writes.py
```

**Writes tested** (each value is read back, then the original is written back):
- A: the state of up to two LoRa relays (skipped without LoRa devices)
- B: the target level of up to two SBUS dimmers, sent twice to check that a repeated write changes nothing
- C: the work mode of the first heat pump manager (heating, cooling, automatic) and its `enabled` flag
- D: the first schedule's `fallback.target_temperature`, raised by 10 (that is 1 °C; skipped when the schedule has no such field)
- E: the alarm, see Phase 4

A request that fails midway can leave a value changed: read the errors in the report.

#### Phase 4: Alarm Testing (Requires Explicit Approval)

**DESTRUCTIVE** — Do not run without explicit user approval and backups. There is no separate alarm run: part E of `validate_api_writes.py` runs only when `SINUM_ALARM_TEST_PIN` is set and at least one zone is disarmed (it skips when every zone is armed). The hub has one arm command (`arm` takes only the PIN), so there are no home and night modes. A throw-away virtual alarm system (`POST /parent-devices/alarm-system`, then `add_zone`) is the safe way to try it: you choose its PIN and delete it afterwards.

```bash
export SINUM_ALARM_TEST_PIN="<PIN>"    # only when alarm testing is approved; runs parts A to E
python3 scripts/validate_api_writes.py
```

**Sequence** (part E):
1. Pick the first disarmed zone
2. Arm it twice with the PIN (the second arm must change nothing)
3. Read the zone back (`armed`)
4. Disarm it

#### Phase 5: WebSocket Event Validation

Connects to `/api/v1/ws` and waits for `device_state_changed` events: it stops after five, checks that every frame is a list, and fails when none arrives within `--timeout` seconds (default 15). Run it while devices change state. The host goes without `http://`.

```bash
python3 tests/hardware_in_loop/hil_websocket.py --host <hub-ip> --token "$SINUM_API_TOKEN" --timeout 30
```

Other event types it receives (for example `motion_detected` or `button_pressed`) are counted and printed, not checked.

### Post-Test Documentation

After all phases complete, update:

- `docs/hardware_smoke_latest.md` — Test dates, hub firmware versions, endpoint counts, PASS/FAIL status
- `docs/live_write_validation_latest.md` — a local report written by `scripts/validate_api_writes.py` (write results, safe devices, excluded operations). It names the hub, so it is ignored by git: do not commit it

Example entry for `hardware_smoke_latest.md`:

```markdown
## 2026-07-01 (v0.7.2 Release Validation)

| Hub | Firmware | Entities | Status |
|---|---|---|---|
| tablica-wtp | 1.24.0-alpha.2 | 295 | ✅ PASS |
| sinum-tablica-sbus-1 | 1.24.0-alpha.4 | 646 | ✅ PASS |
| tablica-video-nowa | 1.24.0-alpha.4 | 105 | ✅ PASS |
| tablicaKlimak | 1.24.0-alpha.4 | 84 | ✅ PASS |
| sinum-tablica-sbus2 | 1.24.0-alpha.3 | 273 | ✅ PASS |

**Result**: 5/5 hubs PASS · No regressions
```

---

## Debugging on a Live Hub

Enable debug logging in HA `configuration.yaml`:

```yaml
logger:
  logs:
    custom_components.sinum: debug
```

Then use the read-only smoke runner (credentials via env, never committed):

```bash
export SINUM_SMOKE_HUBS="SBUS=http://sinum-sbus.local"
export SINUM_PASSWORD=your_password
python3 scripts/hardware_smoke_check.py
```

For deeper probes, run the standalone HIL scripts with a token:

```bash
python3 tests/hardware_in_loop/hil_smoke.py --host sinum-sbus.local --token "$SINUM_API_TOKEN"
python3 tests/hardware_in_loop/hil_api_coverage.py --host sinum-sbus.local --token "$SINUM_API_TOKEN"
python3 tests/hardware_in_loop/hil_websocket.py --host sinum-sbus.local --token "$SINUM_API_TOKEN"
```

---

## Contributing

See [CONTRIBUTING.md](../CONTRIBUTING.md) for the full contribution guide.

Quick checklist before submitting a PR:

- [ ] `ruff check custom_components/` passes
- [ ] `ruff format custom_components/` produces no diffs
- [ ] `mypy custom_components/sinum/ --ignore-missing-imports --no-site-packages` passes
- [ ] `pytest tests/` — all 2600+ non-hardware tests pass
- [ ] `pytest tests/test_code_quality.py` — CC gate clean (no `_LEGACY_ALLOWANCE` entries added)
- [ ] New device types have constants in `const.py`
- [ ] New functionality has at least 3 tests
- [ ] `CHANGELOG.md` updated under `[Unreleased]`
