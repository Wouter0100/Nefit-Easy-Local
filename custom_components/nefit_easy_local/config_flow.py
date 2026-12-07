"""Config flow for the Nefit Easy Local integration."""
from __future__ import annotations

from typing import Any

import voluptuous as vol

from homeassistant.config_entries import ConfigFlow, ConfigFlowResult
from homeassistant.const import CONF_PASSWORD, CONF_PORT

from .const import CONF_ACCESS_KEY, CONF_SERIAL, DEFAULT_PORT, DOMAIN

SCHEMA = vol.Schema(
    {
        vol.Required(CONF_SERIAL): str,
        vol.Required(CONF_ACCESS_KEY): str,
        vol.Required(CONF_PASSWORD): str,
        vol.Required(CONF_PORT, default=DEFAULT_PORT): vol.All(int, vol.Range(min=1, max=65535)),
    }
)


class NefitConfigFlow(ConfigFlow, domain=DOMAIN):
    VERSION = 1

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        if user_input is not None:
            serial = "".join(user_input[CONF_SERIAL].split())
            # The access code is printed in groups; the thermostat uses it without separators.
            access_key = "".join(user_input[CONF_ACCESS_KEY].split()).replace("-", "")
            if not serial.isdigit():
                errors[CONF_SERIAL] = "invalid_serial"
            elif len(access_key) != 16:
                errors[CONF_ACCESS_KEY] = "invalid_access_key"
            else:
                await self.async_set_unique_id(serial)
                self._abort_if_unique_id_configured()
                return self.async_create_entry(
                    title=f"Nefit Easy {serial}",
                    data={**user_input, CONF_SERIAL: serial, CONF_ACCESS_KEY: access_key},
                )
        return self.async_show_form(
            step_id="user",
            data_schema=self.add_suggested_values_to_schema(SCHEMA, user_input or {}),
            errors=errors,
        )
