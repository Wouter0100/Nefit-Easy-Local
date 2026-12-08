"""Nefit Easy Local: control a Nefit Easy thermostat without the Bosch cloud."""
from __future__ import annotations

from dataclasses import dataclass

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_PASSWORD, CONF_PORT, Platform
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryNotReady

from .api import NefitGateway
from .const import CONF_ACCESS_KEY, CONF_SERIAL, DOMAIN
from .coordinator import NefitCoordinator
from .xmpp import Router

PLATFORMS = [
    Platform.BINARY_SENSOR,
    Platform.CLIMATE,
    Platform.NUMBER,
    Platform.SELECT,
    Platform.SENSOR,
    Platform.SWITCH,
]


@dataclass
class NefitData:
    gateway: NefitGateway
    coordinator: NefitCoordinator


type NefitConfigEntry = ConfigEntry[NefitData]


async def async_setup_entry(hass: HomeAssistant, entry: NefitConfigEntry) -> bool:
    port = entry.data[CONF_PORT]
    # One listener per port, shared by all thermostats that use that port.
    routers: dict[int, Router] = hass.data.setdefault(DOMAIN, {})
    router = routers.get(port)
    if router is None:
        router = Router()
        try:
            await router.start("0.0.0.0", port)
        except OSError as err:
            raise ConfigEntryNotReady(f"Cannot listen on TCP port {port}: {err}") from err
        routers[port] = router

    gateway = NefitGateway(
        router, entry.data[CONF_SERIAL], entry.data[CONF_ACCESS_KEY], entry.data[CONF_PASSWORD]
    )
    coordinator = NefitCoordinator(hass, entry, gateway)
    entry.runtime_data = NefitData(gateway, coordinator)
    entry.async_on_unload(entry.add_update_listener(_async_options_updated))
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


async def _async_options_updated(hass: HomeAssistant, entry: NefitConfigEntry) -> None:
    coordinator = entry.runtime_data.coordinator
    if coordinator.gateway.connected:
        await coordinator.async_request_refresh()


async def async_unload_entry(hass: HomeAssistant, entry: NefitConfigEntry) -> bool:
    if not await hass.config_entries.async_unload_platforms(entry, PLATFORMS):
        return False
    entry.runtime_data.gateway.close()
    routers: dict[int, Router] = hass.data[DOMAIN]
    router = routers[entry.data[CONF_PORT]]
    if not router.locals:
        await router.stop()
        del routers[entry.data[CONF_PORT]]
    return True
