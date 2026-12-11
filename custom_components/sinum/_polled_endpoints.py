"""Endpoints read on the sensor platform's clock: weather, energy and the Energy Center details.

Each sensor used to fetch its endpoint by itself every 30 s, one request per sensor, all of them queued
behind the main refresh on the client's request slots (two by default). Now each endpoint with a sensor
in use is read once per cycle, one after another, and an endpoint that fails keeps its last answer, so
its sensors stay available with the old value, as before.
"""

from __future__ import annotations

import logging
from collections.abc import Awaitable, Callable
from datetime import timedelta
from typing import Any

from homeassistant.components.sensor import SensorEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.update_coordinator import CoordinatorEntity, DataUpdateCoordinator

from .api import SinumAuthError, SinumConnectionError, SinumNotSupportedError
from .const import DOMAIN

_LOGGER = logging.getLogger(__name__)

# The sensor platform's polling interval, which these sensors had when they polled by themselves.
POLLED_ENDPOINTS_INTERVAL = timedelta(seconds=30)

Getter = Callable[[], Awaitable[Any]]


async def probe_endpoints(getters: dict[str, Getter]) -> dict[str, Any]:
    """Read each endpoint once; the ones this hub does not answer are left out."""
    answers: dict[str, Any] = {}
    for name, getter in getters.items():
        try:
            answers[name] = await getter()
        except (SinumConnectionError, SinumNotSupportedError):
            _LOGGER.debug("Sinum endpoint %s is not available on this hub", name)
    return answers


async def _read(name: str, getter: Getter, answers: dict[str, Any]) -> None:
    try:
        answers[name] = await getter()
    except (SinumAuthError, SinumConnectionError, SinumNotSupportedError) as err:
        _LOGGER.warning("Could not update Sinum %s, keeping the last value: %s", name, err)
    except Exception:
        _LOGGER.exception("Unexpected error updating Sinum %s, keeping the last value", name)


class SinumPolledEndpoints(DataUpdateCoordinator[dict[str, Any]]):
    """Reads the endpoints in turn, so a cycle holds at most one of the client's request slots."""

    def __init__(
        self,
        hass: HomeAssistant,
        entry: ConfigEntry | None,
        getters: dict[str, Getter],
        answers: dict[str, Any],
    ) -> None:
        super().__init__(
            hass,
            _LOGGER,
            config_entry=entry,
            name=f"{DOMAIN} weather and energy",
            update_interval=POLLED_ENDPOINTS_INTERVAL,
        )
        self._getters = getters
        self.data = answers

    async def _async_update_data(self) -> dict[str, Any]:
        # Only endpoints with a sensor in use: a disabled sensor is not polled, as before.
        in_use = set(self.async_contexts())
        answers = dict(self.data)
        for name, getter in self._getters.items():
            if name in in_use:
                await _read(name, getter, answers)
        return answers


class SinumPolledSensor(CoordinatorEntity[SinumPolledEndpoints], SensorEntity):
    """A sensor that shows a value from one endpoint's last answer."""

    def __init__(self, polled: SinumPolledEndpoints, endpoint: str) -> None:
        super().__init__(polled, context=endpoint)
        self._endpoint = endpoint

    @property
    def _data(self) -> dict[str, Any]:
        return self.coordinator.data.get(self._endpoint) or {}
