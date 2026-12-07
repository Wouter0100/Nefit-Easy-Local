"""Polls the thermostat and holds the latest values."""
from __future__ import annotations

import logging
from datetime import timedelta
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .api import NefitError, NefitGateway
from .const import (
    DOMAIN,
    URI_FIRMWARE,
    URI_OUTDOOR_TEMPERATURE,
    URI_PRESSURE,
    URI_STATUS,
    URI_SUPPLY_TEMPERATURE,
)

_LOGGER = logging.getLogger(__name__)

SCAN_INTERVAL = timedelta(seconds=30)
# Resources that change slowly are read once per this number of polls.
SLOW_EVERY = 4
SLOW_URIS = (URI_SUPPLY_TEMPERATURE, URI_PRESSURE, URI_OUTDOOR_TEMPERATURE)


class NefitCoordinator(DataUpdateCoordinator[dict[str, Any]]):
    """Data: resource URI -> the JSON object the thermostat returned."""

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry, gateway: NefitGateway) -> None:
        super().__init__(
            hass, _LOGGER, config_entry=entry, name=f"{DOMAIN} {gateway.serial}", update_interval=SCAN_INTERVAL
        )
        self.gateway = gateway
        self.firmware: str | None = None
        self._polls = 0
        self.data = {}
        # No data until the thermostat has connected and answered.
        self.last_update_success = False
        gateway.add_state_listener(self._on_state)

    @callback
    def _on_state(self, connected: bool) -> None:
        if connected:
            self._polls = 0
            self.hass.async_create_task(self.async_request_refresh())
        else:
            self.async_set_update_error(UpdateFailed("The thermostat is not connected"))

    async def _async_update_data(self) -> dict[str, Any]:
        if not self.gateway.connected:
            raise UpdateFailed("The thermostat is not connected")
        data = dict(self.data or {})
        try:
            data[URI_STATUS] = await self.gateway.get(URI_STATUS)
            if self._polls % SLOW_EVERY == 0:
                for uri in SLOW_URIS:
                    data[uri] = await self.gateway.get(uri)
            if self.firmware is None:
                self.firmware = (await self.gateway.get(URI_FIRMWARE)).get("value")
        except NefitError as err:
            raise UpdateFailed(str(err)) from err
        self._polls += 1
        return data

    @property
    def status(self) -> dict[str, str]:
        return (self.data or {}).get(URI_STATUS, {}).get("value", {})
