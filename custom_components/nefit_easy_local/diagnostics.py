"""Diagnostics for the Nefit Easy Local integration."""
from __future__ import annotations

from typing import Any

from homeassistant.components.diagnostics import async_redact_data
from homeassistant.const import CONF_PASSWORD
from homeassistant.core import HomeAssistant

from . import NefitConfigEntry
from .const import CONF_ACCESS_KEY, CONF_SERIAL

TO_REDACT = {CONF_SERIAL, CONF_ACCESS_KEY, CONF_PASSWORD}


async def async_get_config_entry_diagnostics(hass: HomeAssistant, entry: NefitConfigEntry) -> dict[str, Any]:
    coordinator = entry.runtime_data.coordinator
    return {
        "entry": async_redact_data(dict(entry.data), TO_REDACT),
        "options": dict(entry.options),
        "connected": coordinator.gateway.connected,
        "firmware": coordinator.firmware,
        "hardware": coordinator.hardware,
        "data": coordinator.data,
    }
