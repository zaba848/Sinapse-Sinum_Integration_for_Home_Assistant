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
    python3 -m pytest tests/hardware_in_loop/test_ha_end_to_end.py -s -p no:randomly

Set only the ids you want to exercise; the other scenarios are skipped.
"""

from __future__ import annotations

import asyncio
import os
import socket
import time
from collections.abc import AsyncIterator, Awaitable, Callable

import pytest
import pytest_socket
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


@pytest.fixture
def expected_lingering_timers() -> bool:
    return True


@pytest.fixture
def expected_lingering_tasks() -> bool:
    return True


@pytest.fixture
async def live(hass) -> AsyncIterator[tuple]:
    """The integration set up against the hub; yields (hass, entry, client)."""
    # The Home Assistant test plugin restricts sockets to 127.0.0.1; this suite talks to a hub.
    pytest_socket.enable_socket()
    socket.socket.connect = pytest_socket._true_connect  # type: ignore[attr-defined]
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
    yield hass, entry, entry.runtime_data.client
    if entry.state is ConfigEntryState.LOADED:
        await hass.config_entries.async_unload(entry.entry_id)
        await hass.async_block_till_done()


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
