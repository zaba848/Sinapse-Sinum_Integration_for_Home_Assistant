"""Every config-flow form must survive Home Assistant's schema serialization.

The frontend and the REST / WebSocket flow views turn ``data_schema`` into JSON in
``_prepare_result_json`` (``voluptuous_serialize`` up to 2026.9, ``probatio`` since), with
``cv.custom_serializer``. A plain function used as a field validator cannot be converted there, so the dialog
fails (HTTP 500 on the REST view). The tests call that same method, so they follow Home Assistant's serializer. The flow unit
tests call the step methods directly and never reach that code, which hid the bug in the options and reconfigure
forms (found on a real Home Assistant 2026.6 when a reconfigure flow was started over REST).
"""

from __future__ import annotations

import json
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest
from homeassistant.helpers.data_entry_flow import FlowManagerIndexView

from custom_components.sinum.const import (
    AUTH_MODE_PASSWORD,
    AUTH_MODE_TOKEN,
    CONF_API_TOKEN,
    CONF_AUTH_MODE,
    CONF_MQTT_ENABLED,
    CONF_MQTT_TOPIC_PREFIX,
    CONF_WS_PATH,
    DEFAULT_WS_PATH,
)

COMPONENT = Path(__file__).resolve().parent.parent / "custom_components" / "sinum"


def serialize(result) -> dict[str, dict]:
    """Serialize a flow result the way Home Assistant does, keyed by field name."""
    assert result["type"] == "form"
    fields = FlowManagerIndexView(None)._prepare_result_json(result)["data_schema"]
    return {field["name"]: field for field in fields}


@pytest.fixture
def mock_aiohttp_session():
    with patch(
        "custom_components.sinum.config_flow.async_get_clientsession",
        return_value=MagicMock(),
    ):
        yield


def _options_flow(hass, *, data=None, options=None):
    from custom_components.sinum.config_flow import SinumOptionsFlow

    entry = MagicMock()
    entry.data = data or {"scan_interval": 30, CONF_MQTT_ENABLED: False}
    entry.options = options or {}
    flow = SinumOptionsFlow(entry)
    flow.hass = hass
    return flow


def _reconfigure_flow(hass, *, options=None):
    from custom_components.sinum.config_flow import SinumConfigFlow

    flow = SinumConfigFlow()
    flow.hass = hass
    flow.context = {}
    entry = MagicMock()
    entry.data = {"host": "10.0.0.1", CONF_AUTH_MODE: AUTH_MODE_TOKEN, CONF_API_TOKEN: "old_token"}
    entry.options = options if options is not None else {}
    flow._get_reconfigure_entry = MagicMock(return_value=entry)
    return flow


class TestFormsSerialize:
    @pytest.mark.asyncio
    async def test_options_form(self, hass):
        fields = serialize(await _options_flow(hass).async_step_init(None))

        assert fields[CONF_WS_PATH]["type"] == "string"
        assert fields[CONF_MQTT_TOPIC_PREFIX]["type"] == "string"

    @pytest.mark.asyncio
    @pytest.mark.parametrize("options", [{}, {CONF_WS_PATH: "/api/v1/events"}])
    async def test_reconfigure_form(self, hass, options):
        fields = serialize(
            await _reconfigure_flow(hass, options=options).async_step_reconfigure(None)
        )

        assert fields[CONF_WS_PATH]["type"] == "string"

    @pytest.mark.asyncio
    async def test_user_token_and_password_forms(self, hass, mock_aiohttp_session):
        from custom_components.sinum.config_flow import SinumConfigFlow

        flow = SinumConfigFlow()
        flow.hass = hass
        flow.context = {}
        flow._host = "192.168.1.100"

        serialize(await flow.async_step_user(None))
        serialize(await flow.async_step_token(None))
        serialize(await flow.async_step_password(None))

    @pytest.mark.asyncio
    async def test_reauth_form(self, hass, mock_aiohttp_session):
        from custom_components.sinum.config_flow import SinumConfigFlow

        flow = SinumConfigFlow()
        flow.hass = hass
        flow.context = {}
        entry = MagicMock()
        entry.data = {
            "host": "192.168.1.100",
            CONF_AUTH_MODE: AUTH_MODE_TOKEN,
            CONF_API_TOKEN: "old_token",
        }
        flow._get_reauth_entry = MagicMock(return_value=entry)

        serialize(await flow.async_step_reauth({}))


class TestOptionsInputErrors:
    @pytest.mark.asyncio
    async def test_invalid_ws_path_shows_field_error(self, hass):
        result = await _options_flow(hass).async_step_init(
            {"scan_interval": 60, CONF_WS_PATH: "wss://hub/api/v1/ws"}
        )

        assert result["type"] == "form"
        assert result["errors"] == {CONF_WS_PATH: "invalid_ws_path"}

    @pytest.mark.asyncio
    async def test_wildcard_topic_prefix_shows_field_error(self, hass):
        result = await _options_flow(hass).async_step_init(
            {"scan_interval": 60, CONF_MQTT_TOPIC_PREFIX: "sinum/+"}
        )

        assert result["type"] == "form"
        assert result["errors"] == {CONF_MQTT_TOPIC_PREFIX: "invalid_mqtt_topic_prefix"}

    @pytest.mark.asyncio
    async def test_both_errors_are_reported_at_once(self, hass):
        result = await _options_flow(hass).async_step_init(
            {CONF_WS_PATH: "http://hub/x", CONF_MQTT_TOPIC_PREFIX: "a/#"}
        )

        assert result["errors"] == {
            CONF_WS_PATH: "invalid_ws_path",
            CONF_MQTT_TOPIC_PREFIX: "invalid_mqtt_topic_prefix",
        }

    @pytest.mark.asyncio
    async def test_form_after_error_keeps_what_the_user_typed(self, hass):
        result = await _options_flow(hass).async_step_init({CONF_WS_PATH: "http://hub/x"})

        assert serialize(result)[CONF_WS_PATH]["description"]["suggested_value"] == "http://hub/x"

    @pytest.mark.asyncio
    async def test_valid_input_is_normalised_and_saved(self, hass):
        result = await _options_flow(hass).async_step_init(
            {
                "scan_interval": 60,
                CONF_WS_PATH: "api/v1/events",
                CONF_MQTT_TOPIC_PREFIX: " sinum/x/ ",
            }
        )

        assert result["type"] == "create_entry"
        assert result["data"][CONF_WS_PATH] == "/api/v1/events"
        assert result["data"][CONF_MQTT_TOPIC_PREFIX] == "sinum/x"

    @pytest.mark.asyncio
    async def test_input_without_the_text_fields_is_saved_as_is(self, hass):
        result = await _options_flow(hass).async_step_init({"scan_interval": 45})

        assert result["type"] == "create_entry"
        assert result["data"] == {"scan_interval": 45}


class TestReconfigureDefaults:
    @pytest.mark.asyncio
    async def test_entry_without_a_saved_ws_path_gets_the_standard_one(self, hass):
        """Submitting the form untouched must validate: the field used to default to None, which is not a str."""
        result = await _reconfigure_flow(hass, options={}).async_step_reconfigure(None)

        submitted = result["data_schema"]({"host": "10.0.0.2", CONF_AUTH_MODE: AUTH_MODE_TOKEN})

        assert submitted[CONF_WS_PATH] == DEFAULT_WS_PATH

    @pytest.mark.asyncio
    async def test_saved_ws_path_stays_the_default(self, hass):
        result = await _reconfigure_flow(
            hass, options={CONF_WS_PATH: "/api/v1/events"}
        ).async_step_reconfigure(None)

        submitted = result["data_schema"]({"host": "10.0.0.2", CONF_AUTH_MODE: AUTH_MODE_TOKEN})

        assert submitted[CONF_WS_PATH] == "/api/v1/events"


class TestReconfigureInputErrors:
    @pytest.mark.asyncio
    async def test_invalid_ws_path_shows_field_error(self, hass, mock_aiohttp_session):
        flow = _reconfigure_flow(hass)

        result = await flow.async_step_reconfigure(
            {"host": "10.0.0.2", CONF_AUTH_MODE: AUTH_MODE_TOKEN, CONF_WS_PATH: "https://hub/ws"}
        )

        assert result["type"] == "form"
        assert result["step_id"] == "reconfigure"
        assert result["errors"] == {CONF_WS_PATH: "invalid_ws_path"}
        serialize(result)


TRANSLATION_FILES = ["strings.json", "translations/en.json", "translations/pl.json"]


def _labels(name: str, step: str) -> set[str]:
    texts = json.loads((COMPONENT / name).read_text(encoding="utf-8"))
    return set(texts["config"]["step"][step].get("data", {}))


class TestFormLabels:
    """A field without a label shows its raw key (``ws_path``) in the dialog."""

    @pytest.mark.asyncio
    @pytest.mark.parametrize("name", TRANSLATION_FILES)
    async def test_every_reconfigure_field_has_a_label(self, hass, name):
        fields = serialize(await _reconfigure_flow(hass).async_step_reconfigure(None))

        assert set(fields) - _labels(name, "reconfigure") == set()

    @pytest.mark.asyncio
    @pytest.mark.parametrize("name", TRANSLATION_FILES)
    @pytest.mark.parametrize("auth_mode", [AUTH_MODE_TOKEN, AUTH_MODE_PASSWORD])
    async def test_every_reauth_field_has_a_label(
        self, hass, mock_aiohttp_session, name, auth_mode
    ):
        from custom_components.sinum.config_flow import SinumConfigFlow

        flow = SinumConfigFlow()
        flow.hass = hass
        flow.context = {}
        entry = MagicMock()
        entry.data = {"host": "192.168.1.100", CONF_AUTH_MODE: auth_mode}
        flow._get_reauth_entry = MagicMock(return_value=entry)

        fields = serialize(await flow.async_step_reauth({}))

        assert set(fields) - _labels(name, "reauth_confirm") == set()


class TestErrorTranslations:
    @pytest.mark.parametrize(
        "name", ["strings.json", "translations/en.json", "translations/pl.json"]
    )
    def test_flow_error_texts_exist(self, name):
        texts = json.loads((COMPONENT / name).read_text(encoding="utf-8"))

        assert texts["config"]["error"]["invalid_ws_path"]
        assert texts["options"]["error"]["invalid_ws_path"]
        assert texts["options"]["error"]["invalid_mqtt_topic_prefix"]
