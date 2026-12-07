"""Polls the thermostat and holds the latest values."""
from __future__ import annotations

import logging
from datetime import datetime, timedelta
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed
from homeassistant.util import dt as dt_util

from .api import NefitError, NefitGateway, format_clock, parse_clock
from .const import CONF_SYNC_CLOCK, DOMAIN, URI_FIRMWARE, URI_HARDWARE, URI_STATUS, URI_TIME

_LOGGER = logging.getLogger(__name__)

SCAN_INTERVAL = timedelta(seconds=30)
# Resources other than the status are read once per this number of polls.
SLOW_EVERY = 4
# The thermostat clock is corrected when it differs more than this from Home Assistant.
CLOCK_TOLERANCE = timedelta(seconds=90)
CLOCK_RETRY = timedelta(minutes=15)


class NefitCoordinator(DataUpdateCoordinator[dict[str, Any]]):
    """Data: resource URI -> the JSON object the thermostat returned."""

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry, gateway: NefitGateway) -> None:
        # Polling runs only while the thermostat is connected; see _on_state.
        super().__init__(
            hass, _LOGGER, config_entry=entry, name=f"{DOMAIN} {gateway.serial}", update_interval=None
        )
        self.gateway = gateway
        self.firmware: str | None = None
        self.hardware: str | None = None
        self._polls = 0
        self._watched: dict[str, int] = {}
        self._clock_attempt: datetime | None = None
        self.data = {}
        # No data until the thermostat has connected and answered.
        self.last_update_success = False
        gateway.add_state_listener(self._on_state)

    @callback
    def watch(self, uri: str) -> None:
        """Poll a resource while an enabled entity uses it."""
        self._watched[uri] = self._watched.get(uri, 0) + 1

    @callback
    def unwatch(self, uri: str) -> None:
        self._watched[uri] = self._watched.get(uri, 1) - 1
        if self._watched[uri] <= 0:
            del self._watched[uri]

    @callback
    def _on_state(self, connected: bool) -> None:
        if connected:
            self._polls = 0
            self.update_interval = SCAN_INTERVAL
            self.hass.async_create_task(self.async_refresh())
        else:
            self.update_interval = None
            self.async_set_update_error(UpdateFailed("The thermostat is not connected"))

    async def _async_update_data(self) -> dict[str, Any]:
        if not self.gateway.connected:
            raise UpdateFailed("The thermostat is not connected")
        data = dict(self.data or {})
        try:
            data[URI_STATUS] = await self.gateway.get(URI_STATUS)
            for uri in list(self._watched):
                if self._polls % SLOW_EVERY == 0 or uri not in data:
                    data[uri] = await self._read(uri)
            if self.firmware is None:
                self.firmware = (await self.gateway.get(URI_FIRMWARE)).get("value")
                self.hardware = (await self.gateway.get(URI_HARDWARE)).get("value")
            await self._sync_clock(data[URI_STATUS])
        except NefitError as err:
            raise UpdateFailed(str(err)) from err
        self._polls += 1
        return data

    async def _read(self, uri: str) -> dict[str, Any] | None:
        try:
            return await self.gateway.get(uri)
        except NefitError as err:
            if not self.gateway.connected:
                raise
            # A resource that this boiler or firmware does not have.
            _LOGGER.debug("Cannot read %s: %s", uri, err)
            return None

    async def _sync_clock(self, status: dict[str, Any]) -> None:
        """Set the thermostat clock. Without the Bosch time service it is lost at a power cycle."""
        if not self.config_entry.options.get(CONF_SYNC_CLOCK, True):
            return
        now = dt_util.now()
        local = now.replace(tzinfo=None)
        current = parse_clock(status.get("value", {}).get("CTD", ""))
        if current is not None and abs(current - local) <= CLOCK_TOLERANCE:
            return
        if self._clock_attempt is not None and now - self._clock_attempt < CLOCK_RETRY:
            return
        self._clock_attempt = now
        try:
            await self.gateway.put(URI_TIME, format_clock(local))
        except NefitError as err:
            if not self.gateway.connected:
                raise
            _LOGGER.warning("Cannot set the thermostat clock: %s", err)
        else:
            _LOGGER.info("Thermostat clock set to %s (it was %s)", format_clock(local), current)

    async def async_write(self, *writes: tuple[str, Any]) -> None:
        """Write resources, then read them and the status back."""
        for uri, value in writes:
            await self.gateway.put(uri, value)
        data = dict(self.data or {})
        data[URI_STATUS] = await self.gateway.get(URI_STATUS)
        for uri, _ in writes:
            if uri in self._watched:
                data[uri] = await self._read(uri)
        self.async_set_updated_data(data)

    @property
    def status(self) -> dict[str, str]:
        return ((self.data or {}).get(URI_STATUS) or {}).get("value", {})

    def value(self, uri: str) -> Any:
        """Return the value of a polled resource, or None when it has none."""
        obj = (self.data or {}).get(uri) or {}
        # A sensor that the thermostat cannot read reports status "error".
        if obj.get("status", "ok") != "ok":
            return None
        return obj.get("value")
