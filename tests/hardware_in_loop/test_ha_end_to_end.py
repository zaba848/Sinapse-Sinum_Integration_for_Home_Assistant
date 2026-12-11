"""Live end-to-end checks: a real Home Assistant core, this integration and a real Sinum hub.

Opt-in. Nothing here runs unless SINUM_HIL_HOST and SINUM_HIL_TOKEN are set, and every scenario
also needs the id of a device it may operate. The tests WRITE to the hub through real Home
Assistant services (cover, light, switch, climate, fan), read the hub back over the raw API (a
PATCH with an unknown key is a silent no-op: the hub answers HTTP 304 and Home Assistant shows no
error) and restore the original state afterwards. Use a test hub.

    export SINUM_HIL_HOST="<hub-ip>"          # host or IP, no scheme
    export SINUM_HIL_TOKEN="<api-token>"
    export SINUM_HIL_SBUS_BLIND=<id>          # blind controller on the SBUS bus
    export SINUM_HIL_SBUS_TILT_BLIND=<id>     # blind controller with tilt (slats)
    export SINUM_HIL_SBUS_DIMMER=<id>
    export SINUM_HIL_SBUS_RELAY=<id>          # a relay that is not managed by something else
    export SINUM_HIL_VIRTUAL_RGB=<id>         # virtual dimmer/RGB integrator
    export SINUM_HIL_WTP_RGB=<id>             # rgb_controller on the WTP bus
    export SINUM_HIL_SBUS_RGB=<id>            # rgb_controller on the SBUS bus
    export SINUM_HIL_SBUS_FAN_COIL=<id>       # SBUS fan coil in manual mode
    export SINUM_HIL_WTP_FAN_COIL_V2=<id>     # WTP fan_coil_v2 (its work modes: off/heating/cooling)
    export SINUM_HIL_SBUS_REGULATOR=<id>      # SBUS temperature regulator
    export SINUM_HIL_VIRTUAL_THERMOSTAT=<id>
    export SINUM_HIL_HEAT_PUMP_MANAGER=<id>   # virtual heat pump manager
    export SINUM_HIL_INTERCOM_RELAY=<id>      # relay of an intercom (video bus)
    export SINUM_HIL_OCPP_CHARGER=<id>        # OCPP connector (car_charger) of a charge point
    export SINUM_HIL_REBOOT=1                 # restart the hub (it is down for about a minute)
    export SINUM_HIL_BRIDGE=1                 # install the bridge, push to user 1, delete the bridge
    export SINUM_HIL_BRIDGE_UPDATE=1          # update an older bridge in place, push to user 1, keep it
                                              # (for a hub whose bridge another installation uses)

The alarm scenarios need no id: they create a throw-away virtual alarm system with its own random
PIN on the hub and delete it again (the PIN never appears in an assertion message).
    python3 -m pytest tests/hardware_in_loop/test_ha_end_to_end.py -s -p no:randomly

Set only the ids you want to exercise; the other scenarios are skipped.
"""

from __future__ import annotations

import asyncio
import json
import os
import secrets
import socket
import time
from collections.abc import AsyncIterator, Awaitable, Callable
from unittest.mock import AsyncMock, patch

import pytest
import pytest_socket
from homeassistant.components.alarm_control_panel import AlarmControlPanelEntityFeature
from homeassistant.config_entries import ConfigEntryState
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import entity_registry as er
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.sinum._api_errors import SinumConnectionError
from custom_components.sinum.const import (
    AUTH_MODE_TOKEN,
    CONF_API_TOKEN,
    CONF_AUTH_MODE,
    CONF_MQTT_ENABLED,
    CONF_WS_ENABLED,
    DOMAIN,
)

HOST = os.environ.get("SINUM_HIL_HOST")
TOKEN = os.environ.get("SINUM_HIL_TOKEN")

pytestmark = [
    pytest.mark.hardware,
    pytest.mark.skipif(
        not (HOST and TOKEN), reason="live hub: set SINUM_HIL_HOST and SINUM_HIL_TOKEN"
    ),
    pytest.mark.usefixtures("enable_custom_integrations", "socket_enabled"),
]


def _device_id(name: str) -> int:
    value = os.environ.get(f"SINUM_HIL_{name}")
    if not value:
        pytest.skip(f"set SINUM_HIL_{name} to run this scenario")
    return int(value)


# ---------------------------------------------------------------------------- fixtures


@pytest.fixture(autouse=True)
def _no_bridge_install(request):
    """The unit-test default keeps the bridge off the hub; only the bridge scenario installs it."""
    if "bridge" in request.node.name:
        yield
        return
    with patch("custom_components.sinum.ensure_bridge", AsyncMock(return_value=None)):
        yield


@pytest.fixture
def expected_lingering_timers() -> bool:
    return True


@pytest.fixture
def expected_lingering_tasks() -> bool:
    return True


def _allow_hub_sockets() -> None:
    # The Home Assistant test plugin restricts sockets to 127.0.0.1; this suite talks to a hub.
    pytest_socket.enable_socket()
    socket.socket.connect = pytest_socket._true_connect  # type: ignore[attr-defined]


@pytest.fixture
async def live(hass) -> AsyncIterator[tuple]:
    """The integration set up against the hub; yields (hass, entry, client)."""
    _allow_hub_sockets()
    entry = await _set_up_entry(hass)
    yield hass, entry, entry.runtime_data.client
    if entry.state is ConfigEntryState.LOADED:
        await hass.config_entries.async_unload(entry.entry_id)
        await hass.async_block_till_done()


async def _set_up_entry(hass) -> MockConfigEntry:
    entry = MockConfigEntry(
        domain=DOMAIN,
        entry_id="hil_live",
        title="live hub",
        data={
            "host": HOST,
            CONF_AUTH_MODE: AUTH_MODE_TOKEN,
            CONF_API_TOKEN: TOKEN,
            CONF_WS_ENABLED: False,
            CONF_MQTT_ENABLED: False,
        },
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert entry.state is ConfigEntryState.LOADED
    return entry


def _entity_id(hass, entry, suffix: str, domain: str) -> str:
    entity_id = er.async_get(hass).async_get_entity_id(domain, DOMAIN, f"{entry.entry_id}_{suffix}")
    assert entity_id is not None, f"no {domain} entity for unique id suffix {suffix}"
    return entity_id


async def _call(hass, domain: str, service: str, entity_id: str, **data) -> None:
    await hass.services.async_call(domain, service, {"entity_id": entity_id, **data}, blocking=True)


async def _until(predicate: Callable[[], Awaitable[bool]], timeout: float = 40.0) -> bool:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        try:
            if await predicate():
                return True
        except (
            SinumConnectionError
        ):  # the hub may drop one request; keep polling until the deadline
            pass
        await asyncio.sleep(1.0)
    return False


async def _refresh(hass, entry) -> None:
    await entry.runtime_data.async_refresh()
    await hass.async_block_till_done()


# ---------------------------------------------------------------------------- scenarios


async def test_integration_loads_without_warnings(live, caplog) -> None:
    hass, entry, _ = live
    problems = [
        r.getMessage()
        for r in caplog.records
        if r.levelname in ("WARNING", "ERROR", "CRITICAL")
        and r.name.startswith("custom_components.sinum")
    ]
    assert not problems, problems[:3]
    assert entry.runtime_data.last_update_success


async def test_blind_position_stop_and_close(live) -> None:
    """Commands go to POST /command: the legacy PATCH {"command": ...} is ignored by the hub."""
    hass, entry, client = live
    blind = _device_id("SBUS_BLIND")
    entity = _entity_id(hass, entry, f"sbus_{blind}", "cover")

    async def at(key: str, value: int) -> bool:
        return (await client.get_sbus_device(blind)).get(key) == value

    try:
        await _call(hass, "cover", "set_cover_position", entity, position=25)
        assert hass.states.get(entity).state == "opening"
        assert await _until(lambda: at("current_opening", 25)), "hub did not reach 25 %"
        await _refresh(hass, entry)
        assert hass.states.get(entity).attributes["current_position"] == 25

        await _call(hass, "cover", "set_cover_position", entity, position=70)
        await asyncio.sleep(3.5)
        await _call(hass, "cover", "stop_cover", entity)
        await asyncio.sleep(1.5)
        stopped = await client.get_sbus_device(blind)
        assert stopped["target_opening"] == stopped["current_opening"]
        assert 25 < stopped["current_opening"] < 70

        await _call(hass, "cover", "stop_cover", entity)  # idle stop: the hub answers 304, no error
        await _call(hass, "cover", "close_cover", entity)
        assert hass.states.get(entity).state == "closing"
    finally:
        await client.command_device("sbus", blind, "down")
        await _until(lambda: at("current_opening", 0), 60)


async def test_blind_tilt(live) -> None:
    hass, entry, client = live
    blind = _device_id("SBUS_TILT_BLIND")
    entity = _entity_id(hass, entry, f"sbus_{blind}", "cover")
    original = (await client.get_sbus_device(blind))["current_tilt"]
    try:
        for target in (50, 10):
            await _call(hass, "cover", "set_cover_tilt_position", entity, tilt_position=target)

            async def reached(value: int = target) -> bool:
                return (await client.get_sbus_device(blind)).get("current_tilt") == value

            assert await _until(reached, 20), f"tilt did not reach {target}"
            await _refresh(hass, entry)
            assert hass.states.get(entity).attributes["current_tilt_position"] == target
    finally:
        await client.command_device("sbus", blind, "tilt", {"tilt": original})


async def test_dimmer(live) -> None:
    hass, entry, client = live
    dimmer = _device_id("SBUS_DIMMER")
    entity = _entity_id(hass, entry, f"sbus_{dimmer}", "light")
    original = await client.get_sbus_device(dimmer)
    try:
        await _call(hass, "light", "turn_on", entity, brightness=102)  # 40 %
        device = await client.get_sbus_device(dimmer)
        assert (device["state"], device["target_level"]) == (True, 40)
        assert hass.states.get(entity).attributes["brightness"] == 102
        # the lowest HA brightness would round to 0 %; target_level starts at 1 (0 is HTTP 422)
        await _call(hass, "light", "turn_on", entity, brightness=1)
        assert (await client.get_sbus_device(dimmer))["target_level"] == 1
        await _call(hass, "light", "turn_off", entity)
        assert (await client.get_sbus_device(dimmer))["state"] is False
    finally:
        # level first, state second: a PATCH carrying both can leave the dimmer on
        await client.patch_sbus_device(dimmer, {"target_level": original["target_level"]})
        await client.patch_sbus_device(dimmer, {"state": original["state"]})


async def test_relay(live) -> None:
    hass, entry, client = live
    relay = _device_id("SBUS_RELAY")
    entity = _entity_id(hass, entry, f"sbus_{relay}", "switch")
    original = (await client.get_sbus_device(relay))["state"]
    try:
        await _call(hass, "switch", "turn_off" if original else "turn_on", entity)
    except HomeAssistantError as err:
        pytest.skip(f"the hub refuses this relay: {err}")
    try:
        assert (await client.get_sbus_device(relay))["state"] is (not original)
        assert hass.states.get(entity).state == ("off" if original else "on")
    finally:
        await client.patch_sbus_device(relay, {"state": original})


async def test_virtual_rgb_integrator(live) -> None:
    """led_color and white_temperature are read-only: colour goes through commands."""
    hass, entry, client = live
    integrator = _device_id("VIRTUAL_RGB")
    entity = _entity_id(hass, entry, f"virtual_{integrator}", "light")
    original = await client.get_virtual_device(integrator)
    try:
        await _call(hass, "light", "turn_on", entity, hs_color=[0, 100])
        await asyncio.sleep(1.5)
        assert (await client.get_virtual_device(integrator))["led_color"].lower().startswith("#ff")
        await _call(hass, "light", "turn_on", entity, color_temp_kelvin=5000)
        await asyncio.sleep(1.5)
        assert (await client.get_virtual_device(integrator))["white_temperature"] == 5000
        await _call(hass, "light", "turn_on", entity, brightness=128)
        await asyncio.sleep(1.5)
        assert (await client.get_virtual_device(integrator))["brightness"] == 50
    finally:
        await client.command_device(
            "virtual", integrator, "set_color", {"set_color": ["#FFFFFF", 1]}
        )
        await client.command_device(
            "virtual",
            integrator,
            "set_temperature",
            {"set_temperature": [original.get("white_temperature") or 3000, 1]},
        )
        await client.command_device(
            "virtual",
            integrator,
            "set_brightness",
            {"set_brightness": [original.get("brightness") or 100, 1]},
        )


async def _check_bus_rgb_controller(live, bus: str, env_name: str) -> None:
    """``led_color`` and ``brightness`` are read-only outputs: only commands move the LED."""
    hass, entry, client = live
    device_id = _device_id(env_name)
    entity = _entity_id(hass, entry, f"{bus}_{device_id}", "light")
    read = client.get_wtp_device if bus == "wtp" else client.get_sbus_device
    original = await read(device_id)
    try:
        await _call(hass, "light", "turn_on", entity, hs_color=[0, 100])
        await asyncio.sleep(1.5)
        device = await read(device_id)
        assert device["state"] is True
        assert device["led_color"].lower().startswith("#ff"), device["led_color"]
        assert device["color_mode"] == "rgb", device["color_mode"]
        await _call(hass, "light", "turn_on", entity, hs_color=[240, 100])
        await asyncio.sleep(1.5)
        assert (await read(device_id))["led_color"].lower().endswith("ff")
        await _call(hass, "light", "turn_on", entity, brightness=128)
        await asyncio.sleep(1.5)
        assert (await read(device_id))["brightness"] == 50
        await _call(hass, "light", "turn_off", entity)
        await asyncio.sleep(1.5)
        assert (await read(device_id))["state"] is False
    finally:
        # Back to white temperature mode first (a colour command switches it to rgb), then the
        # brightness and the power state the controller had.
        await client.command_device(
            bus,
            device_id,
            "set_temperature",
            {"set_temperature": [original.get("white_temperature") or 3000, 1]},
        )
        await client.command_device(
            bus,
            device_id,
            "set_brightness",
            {"set_brightness": [original.get("brightness") or 100, 1]},
        )
        await client.command_device(
            bus, device_id, "turn_on" if original.get("state") else "turn_off", None
        )


async def test_wtp_rgb_controller(live) -> None:
    await _check_bus_rgb_controller(live, "wtp", "WTP_RGB")


async def test_sbus_rgb_controller(live) -> None:
    await _check_bus_rgb_controller(live, "sbus", "SBUS_RGB")


async def test_fan_coil_gear(live) -> None:
    """fan is an object: PATCH {"fan.manual_fan_gear": ...} is ignored (HTTP 304)."""
    hass, entry, client = live
    fan_coil = _device_id("SBUS_FAN_COIL")
    entity = _entity_id(hass, entry, f"sbus_{fan_coil}", "climate")
    original = (await client.get_sbus_device(fan_coil))["fan"]["manual_fan_gear"]
    target, mode = ("first", "1") if original != "first" else ("second", "2")
    try:
        await _call(hass, "climate", "set_fan_mode", entity, fan_mode=mode)
        assert (await client.get_sbus_device(fan_coil))["fan"]["manual_fan_gear"] == target
        fan_entity = _entity_id(hass, entry, f"sbus_{fan_coil}_fan", "fan")
        await _call(hass, "fan", "set_preset_mode", fan_entity, preset_mode="3")
        assert (await client.get_sbus_device(fan_coil))["fan"]["manual_fan_gear"] == "third"
    finally:
        await client.patch_sbus_device(fan_coil, {"fan": {"manual_fan_gear": original}})


async def _check_fan_coil_power(live, bus: str, env_name: str) -> None:
    """Switching a unit on again must use a work mode the unit accepts.

    WTP ``fan_coil_v2`` answers HTTP 422 to ``work_mode: automatic`` (it only has
    off/heating/cooling), SBUS ``fan_coil`` accepts it.
    """
    hass, entry, client = live
    device_id = _device_id(env_name)
    fan_entity = _entity_id(hass, entry, f"{bus}_{device_id}_fan", "fan")
    read = client.get_wtp_device if bus == "wtp" else client.get_sbus_device
    original = (await read(device_id))["work_mode"]
    try:
        await _call(hass, "fan", "turn_off", fan_entity)
        assert (await read(device_id))["work_mode"] == "off"
        await _call(hass, "fan", "turn_on", fan_entity)
        turned_on = (await read(device_id))["work_mode"]
        assert turned_on in {"heating", "cooling"} if bus == "wtp" else turned_on != "off"
    finally:
        patch = client.patch_wtp_device if bus == "wtp" else client.patch_sbus_device
        await patch(device_id, {"work_mode": original})


async def test_wtp_fan_coil_v2_power(live) -> None:
    await _check_fan_coil_power(live, "wtp", "WTP_FAN_COIL_V2")


async def test_sbus_fan_coil_power(live) -> None:
    await _check_fan_coil_power(live, "sbus", "SBUS_FAN_COIL")


async def test_regulator_temperature_and_mode(live) -> None:
    hass, entry, client = live
    regulator = _device_id("SBUS_REGULATOR")
    entity = _entity_id(hass, entry, f"sbus_regulator_{regulator}", "climate")
    original = await client.get_sbus_device(regulator)
    new = round(original["target_temperature"] / 10 + 1.0, 1)
    try:
        await _call(hass, "climate", "set_temperature", entity, temperature=new)
        assert (await client.get_sbus_device(regulator))["target_temperature"] == round(new * 10)
        await _call(hass, "climate", "set_hvac_mode", entity, hvac_mode="off")
        assert (await client.get_sbus_device(regulator))["system_mode"] == "off"
    finally:
        await client.patch_sbus_device(
            regulator, {"target_temperature": original["target_temperature"]}
        )
        await client.patch_sbus_device(regulator, {"system_mode": original["system_mode"]})


async def test_virtual_thermostat_temperature(live) -> None:
    hass, entry, client = live
    thermostat = _device_id("VIRTUAL_THERMOSTAT")
    entity = _entity_id(hass, entry, f"virtual_{thermostat}", "climate")
    original = (await client.get_virtual_device(thermostat))["target_temperature"]
    new = round(original / 10 + 1.0, 1)
    try:
        await _call(hass, "climate", "set_temperature", entity, temperature=new)
        assert (await client.get_virtual_device(thermostat))["target_temperature"] == round(
            new * 10
        )
    finally:
        await client.patch_virtual_device(thermostat, {"target_temperature": original})


async def test_heat_pump_manager(live) -> None:
    """``target_temperature.current`` is read-only (HTTP 422): the mode's own key must be written."""
    hass, entry, client = live
    manager = _device_id("HEAT_PUMP_MANAGER")
    entity = _entity_id(hass, entry, f"virtual_{manager}", "climate")
    original = await client.get_virtual_device(manager)
    mode = original["work_mode"]
    start = original["target_temperature"][mode]
    new = round(start / 10 + 1.0, 1)
    try:
        await _call(hass, "climate", "set_temperature", entity, temperature=new)
        target = (await client.get_virtual_device(manager))["target_temperature"]
        assert (target[mode], target["current"]) == (round(new * 10), round(new * 10))
        await _call(hass, "climate", "set_hvac_mode", entity, hvac_mode="cool")
        assert (await client.get_virtual_device(manager))["work_mode"] == "cooling"
    finally:
        await client.patch_virtual_device(
            manager,
            {
                "enabled": original["enabled"],
                "work_mode": mode,
                "target_temperature": {mode: start},
            },
        )


async def test_intercom_relay_and_only_real_cameras(live) -> None:
    hass, entry, client = live
    relay = _device_id("INTERCOM_RELAY")
    entity = _entity_id(hass, entry, f"video_{relay}_relay", "switch")
    original = (await client.get_video_device(relay))["state"]
    try:
        await _call(hass, "switch", "turn_off" if original else "turn_on", entity)
        assert (await client.get_video_device(relay))["state"] is (not original)
    finally:
        await client.patch_video_device(relay, {"state": original})
    # the parts of an intercom (relays, inputs, sensors) are not cameras
    video = await client.get_video_devices()
    parts = {"relay", "two_state_input_sensor", "motion_sensor", "light_sensor"}
    cameras = [d for d in video if d.get("type") not in parts]
    registered = [
        e
        for e in er.async_get(hass).entities.values()
        if e.platform == DOMAIN and e.domain == "camera"
    ]
    assert len(registered) == len(cameras)


# ---------------------------------------------------------------------------- alarm

_ALARM_PARENTS = "/api/v1/parent-devices/alarm-system"
_ARMED_STATES = {"arming", "armed_away"}


def _random_code() -> str:
    return "".join(secrets.choice("0123456789") for _ in range(6))


async def _zone_of(client, parent_id: int) -> dict:
    zones = [z for z in await client.get_alarm_devices() if z.get("parent_id") == parent_id]
    assert zones, "the new alarm system has no zone"
    return zones[0]


async def _delete_alarm_system(client, parent_id: int, modification_code: str) -> None:
    """Delete the throw-away system; the hub wants its modification code as ``pin_code``."""
    await client._request(  # noqa: SLF001 - the client has no write method for alarm systems
        "DELETE", f"{_ALARM_PARENTS}/{parent_id}", params={"pin_code": modification_code}
    )


@pytest.fixture
async def alarm_zone(live) -> AsyncIterator[tuple]:
    """A throw-away virtual alarm system with one zone, removed again after the test.

    The hub is changed through the raw API (the integration only controls zones); the entry is
    then reloaded so the new zone becomes an entity. Yields (hass, entry, zone id, main PIN).
    """
    hass, entry, client = live
    main_pin, modification_code = _random_code(), _random_code()
    parent_id = None
    try:
        parent = await client._request(  # noqa: SLF001
            "POST",
            _ALARM_PARENTS,
            json={
                "type": "virtual_alarm_system",
                "name": "ZZ HA test alarm",
                "main_pin_code": main_pin,
                "modification_access_code": modification_code,
                "pin_codes": [],
                "associations": {"outputs": []},
            },
        )
        parent_id = parent["id"]
        await client._request(  # noqa: SLF001
            "POST",
            f"{_ALARM_PARENTS}/{parent_id}/command/add_zone",
            json={"add_zone": {"name": "ZZ test zone"}},
        )
        zone = await _zone_of(client, parent_id)
        assert await hass.config_entries.async_reload(entry.entry_id)
        await hass.async_block_till_done()
        yield hass, entry, zone["id"], main_pin
    finally:
        if parent_id is not None:
            await _delete_alarm_system(client, parent_id, modification_code)
            left = [p for p in await client.get_alarm_devices() if p.get("parent_id") == parent_id]
            assert not left, "the throw-away alarm zone is still on the hub"


async def _zone_status(client, zone_id: int) -> str:
    return (await client.get_alarm_device(zone_id))["zone_status"]


async def test_alarm_arm_and_disarm_with_pin(alarm_zone) -> None:
    """The panel offers Away only; arming and disarming need the PIN, and the hub checks it."""
    hass, entry, zone_id, pin = alarm_zone
    client = entry.runtime_data.client
    entity = _entity_id(hass, entry, f"alarm_{zone_id}", "alarm_control_panel")
    state = hass.states.get(entity)
    assert state.state == "disarmed"
    assert state.attributes["supported_features"] == AlarmControlPanelEntityFeature.ARM_AWAY
    assert state.attributes["code_format"] == "number"

    # no code: refused before anything is sent to the hub
    with pytest.raises(HomeAssistantError):
        await _call(hass, "alarm_control_panel", "alarm_arm_away", entity)
    assert await _zone_status(client, zone_id) == "disarmed"

    # a wrong code: the hub answers HTTP 200 and does not arm the zone, the panel says so
    wrong = "".join(str((int(c) + 1) % 10) for c in pin)
    with pytest.raises(HomeAssistantError, match="did not arm"):
        await _call(hass, "alarm_control_panel", "alarm_arm_away", entity, code=wrong)
    assert await _zone_status(client, zone_id) == "disarmed"
    assert hass.states.get(entity).state == "disarmed"

    # the right code: exit delay first (arming), then armed_away
    await _call(hass, "alarm_control_panel", "alarm_arm_away", entity, code=pin)
    assert hass.states.get(entity).state in _ARMED_STATES

    async def armed() -> bool:
        return await _zone_status(client, zone_id) == "armed"

    assert await _until(armed, 60), "the zone did not finish its exit delay"
    await _refresh(hass, entry)
    assert hass.states.get(entity).state == "armed_away"

    # disarming with a wrong code leaves the zone armed, the right one disarms it
    with pytest.raises(HomeAssistantError, match="did not disarm"):
        await _call(hass, "alarm_control_panel", "alarm_disarm", entity, code=wrong)
    assert await _zone_status(client, zone_id) == "armed"
    await _call(hass, "alarm_control_panel", "alarm_disarm", entity, code=pin)
    assert await _zone_status(client, zone_id) == "disarmed"
    assert hass.states.get(entity).state == "disarmed"


# ---------------------------------------------------------------------------- OCPP charger


async def _ocpp_auto_charge(client, parent_id: int) -> bool:
    parents = await client._request("GET", f"/api/v1/parent-devices/ocpp/{parent_id}")  # noqa: SLF001
    return bool(parents["auto_charge"])


async def test_ocpp_auto_charge_setting(live) -> None:
    """``auto_charge`` is a setting of the charge point (the parent), not of the connector.

    One quick write on the one setting that moves nothing physical (no vehicle is started or
    stopped, no card or tag is touched); the original value is put back afterwards.
    """
    hass, entry, client = live
    charger = _device_id("OCPP_CHARGER")
    entity = _entity_id(hass, entry, f"ocpp_{charger}_auto_charge", "switch")
    parent_id = (await client.get_ocpp_device(charger))["parent_id"]
    original = await _ocpp_auto_charge(client, parent_id)
    assert hass.states.get(entity).state == ("on" if original else "off")
    try:
        await _call(hass, "switch", "turn_off" if original else "turn_on", entity)
        assert await _ocpp_auto_charge(client, parent_id) is (not original)
        assert hass.states.get(entity).state == ("off" if original else "on")
    finally:
        await client.patch_ocpp_parent(parent_id, {"auto_charge": original})
    assert await _ocpp_auto_charge(client, parent_id) is original


async def test_ocpp_start_and_stop_charge_commands(live) -> None:
    """The hub accepts ``start_charge`` and ``stop_charge``; the switch follows ``connector_status``.

    Without a vehicle plugged in the connector stays ``available``, so no charge starts and the
    switch has to stay off: it shows what the connector does, not what was asked for.
    """
    hass, entry, client = live
    charger = _device_id("OCPP_CHARGER")
    entity = _entity_id(hass, entry, f"ocpp_{charger}_charging", "switch")
    original = (await client.get_ocpp_device(charger))["connector_status"]
    if original != "available":
        pytest.skip(f"the connector is {original}: this scenario needs an idle connector")
    try:
        await _call(hass, "switch", "turn_on", entity)
        await asyncio.sleep(2)
        assert (await client.get_ocpp_device(charger))["connector_status"] == "available"
        assert hass.states.get(entity).state == "off"
    finally:
        await _call(hass, "switch", "turn_off", entity)
    await asyncio.sleep(2)
    assert (await client.get_ocpp_device(charger))["connector_status"] == original
    assert hass.states.get(entity).state == "off"


async def test_hub_reboot_service_and_recovery(live) -> None:
    """sinum.reboot_hub restarts the hub; the entry recovers once /info answers again."""
    if os.environ.get("SINUM_HIL_REBOOT") != "1":
        pytest.skip("set SINUM_HIL_REBOOT=1 to restart the hub")
    hass, entry, client = live
    registry = er.async_get(hass)
    button = registry.async_get(_entity_id(hass, entry, "hub_reboot", "button"))
    assert button is not None and button.disabled_by is not None, "the restart button must be off"
    uptime_before = (await client.get_hub_info())["uptime"]

    await hass.services.async_call(DOMAIN, "reboot_hub", {}, blocking=True)

    async def down() -> bool:
        try:
            await client.get_hub_info()
        except SinumConnectionError:
            return True
        return False

    async def back() -> bool:
        return (await client.get_hub_info())["uptime"] < uptime_before

    assert await _until(down, 60), "the hub kept answering after the restart request"
    assert await _until(back, 300), "the hub did not come back with a fresh uptime"
    await _refresh(hass, entry)
    assert entry.runtime_data.last_update_success
    uptime = hass.states.get(_entity_id(hass, entry, "hub_uptime", "sensor"))
    assert uptime is not None and uptime.state not in ("unavailable", "unknown")


async def test_bridge_notify_event_and_function_call(live) -> None:
    """The bridge custom device: installed on setup, push through the service, hub event, Lua call.

    Pushes go to Sinum user 1 only. The bridge is deleted at the end, so the hub is left as found.
    """
    if os.environ.get("SINUM_HIL_BRIDGE") != "1":
        pytest.skip("set SINUM_HIL_BRIDGE=1 to install the bridge on the hub")
    from custom_components.sinum.bridge import remove_bridge
    from custom_components.sinum.lifecycle import start_ws_bridge, stop_ws_bridge

    hass, entry, client = live
    coordinator = entry.runtime_data
    bridge_id = coordinator.bridge_device_id
    assert bridge_id is not None, "setup did not install the bridge"
    status_entity = _entity_id(hass, entry, "bridge_status", "sensor")
    event_entity = _entity_id(hass, entry, "bridge_event", "event")

    async def status() -> str:
        device = await client.get_virtual_device(bridge_id)
        return next(e["value"] for e in device["elements"] if e["name"] == "status")

    async def status_has(text: str) -> bool:
        return text in await status()

    await start_ws_bridge(hass, entry, coordinator, {CONF_WS_ENABLED: True})
    try:
        device = await client.get_virtual_device(bridge_id)
        assert device["integration_uid"] == "ha-bridge" and device["bannable"] is False
        assert await _until(lambda: status_has("init ok"), 20), await status()

        await hass.services.async_call(
            DOMAIN,
            "send_notification",
            {"title": "HA bridge test", "message": "HIL push", "users": [1]},
            blocking=True,
        )
        assert await _until(lambda: status_has("notify ok: info"), 20), await status()

        await client.command_device(
            "virtual",
            bridge_id,
            "event",
            {"event": json.dumps({"name": "hil", "payload": {"n": 1}})},
        )

        async def event_arrived() -> bool:
            state = hass.states.get(event_entity)
            return state is not None and state.attributes.get("name") == "hil"

        assert await _until(event_arrived, 20), hass.states.get(event_entity)
        assert hass.states.get(event_entity).attributes["payload"] == {"n": 1}

        await hass.services.async_call(
            DOMAIN, "call_hub_function", {"function": "ping", "argument": "hil"}, blocking=True
        )
        assert await _until(lambda: status_has("call ok: pong hil"), 20), await status()
        await asyncio.sleep(1.0)
        assert "call ok: pong hil" in hass.states.get(status_entity).state

        # a runaway automation is capped on the hub, and the device is not banned for it
        for i in range(12):
            await client.command_device(
                "virtual",
                bridge_id,
                "notify",
                {"notify": json.dumps({"title": f"cap {i}", "users": [99999]})},
            )
        assert await _until(lambda: status_has("too many notifications"), 20), await status()
        assert (await client.get_virtual_device(bridge_id))["banned"] is False
    finally:
        await stop_ws_bridge(entry.entry_id)
        await remove_bridge(coordinator)
    remaining = [
        d for d in await client.get_virtual_devices() if d.get("integration_uid") == "ha-bridge"
    ]
    assert remaining == [], "the bridge was not removed from the hub"


def _all_text(value) -> str:
    """Every string inside a hub answer, whatever its shape (the Lua endpoint wraps the code)."""
    if isinstance(value, str):
        return value
    if isinstance(value, dict):
        return "\n".join(_all_text(v) for v in value.values())
    if isinstance(value, list):
        return "\n".join(_all_text(v) for v in value)
    return ""


async def test_bridge_updates_in_place_and_stays(hass) -> None:
    """An older bridge that another Home Assistant uses is updated in place and left on the hub.

    For a hub whose bridge belongs to a running installation: same device id, new version and
    code, the user's ha_functions kept, one push to Sinum user 1. Nothing is deleted.
    """
    if os.environ.get("SINUM_HIL_BRIDGE_UPDATE") != "1":
        pytest.skip("set SINUM_HIL_BRIDGE_UPDATE=1 to update the hub's bridge in place")
    from homeassistant.helpers.aiohttp_client import async_get_clientsession

    from custom_components.sinum.api import SinumClient
    from custom_components.sinum.const import BRIDGE_UID, BRIDGE_VERSION
    from custom_components.sinum.lifecycle import start_ws_bridge, stop_ws_bridge

    _allow_hub_sockets()
    raw = SinumClient(HOST, async_get_clientsession(hass), api_token=TOKEN)

    async def bridges() -> list[dict]:
        listed = await raw.get_virtual_devices()
        return [d for d in listed if d.get("integration_uid") == BRIDGE_UID]

    before = await bridges()
    if len(before) != 1 or before[0].get("integration_version") == BRIDGE_VERSION:
        pytest.skip(f"needs exactly one bridge older than {BRIDGE_VERSION} on the hub: {before}")
    bridge_id = int(before[0]["id"])

    entry = await _set_up_entry(hass)
    coordinator = entry.runtime_data
    try:
        assert coordinator.bridge_device_id == bridge_id, "a new bridge was installed"
        after = await bridges()
        assert [int(d["id"]) for d in after] == [bridge_id]
        device = await raw.get_virtual_device(bridge_id)
        assert device["integration_version"] == BRIDGE_VERSION
        assert device["banned"] is False
        code = _all_text(await raw._request("GET", f"/api/v1/devices/virtual/{bridge_id}/lua"))
        assert f'BRIDGE_VERSION = "{BRIDGE_VERSION}"' in code

        async def status_has(text: str) -> bool:
            current = await raw.get_virtual_device(bridge_id)
            return text in next(e["value"] for e in current["elements"] if e["name"] == "status")

        await start_ws_bridge(hass, entry, coordinator, {CONF_WS_ENABLED: True})
        # ha_functions is not part of the update, so the shipped ping still answers
        await hass.services.async_call(
            DOMAIN, "call_hub_function", {"function": "ping", "argument": "upd"}, blocking=True
        )
        assert await _until(lambda: status_has("call ok: pong upd"), 20)

        event_entity = _entity_id(hass, entry, "bridge_event", "event")
        await raw.command_device(
            "virtual", bridge_id, "event", {"event": json.dumps({"name": "upd", "payload": 1})}
        )

        async def event_arrived() -> bool:
            state = hass.states.get(event_entity)
            return state is not None and state.attributes.get("name") == "upd"

        assert await _until(event_arrived, 20), hass.states.get(event_entity)

        await hass.services.async_call(
            DOMAIN,
            "send_notification",
            {"title": "HA bridge test", "message": f"update {BRIDGE_VERSION}", "users": [1]},
            blocking=True,
        )
        assert await _until(lambda: status_has("notify ok: info"), 20)
    finally:
        await stop_ws_bridge(entry.entry_id)
        await hass.config_entries.async_unload(entry.entry_id)
        await hass.async_block_till_done()
    assert [int(d["id"]) for d in await bridges()] == [bridge_id], "the bridge must stay"
