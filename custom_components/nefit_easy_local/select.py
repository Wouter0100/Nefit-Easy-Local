"""Selects of the Nefit Easy thermostat."""
from __future__ import annotations

from homeassistant.components.select import SelectEntity
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from . import NefitConfigEntry
from .const import URI_ACTIVE_PROGRAM
from .coordinator import NefitCoordinator
from .entity import NefitEntity

# Option -> value of the resource.
PROGRAMS = {"clock_1": 0, "clock_2": 1}


async def async_setup_entry(
    hass: HomeAssistant, entry: NefitConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    async_add_entities([NefitActiveProgram(entry.runtime_data.coordinator)])


class NefitActiveProgram(NefitEntity, SelectEntity):
    """The clock program that the thermostat follows in clock mode."""

    _attr_options = list(PROGRAMS)
    _attr_entity_category = EntityCategory.CONFIG
    uris = (URI_ACTIVE_PROGRAM,)

    def __init__(self, coordinator: NefitCoordinator) -> None:
        super().__init__(coordinator, "active_program")

    @property
    def current_option(self) -> str | None:
        value = self.coordinator.value(URI_ACTIVE_PROGRAM)
        return next((option for option, number in PROGRAMS.items() if number == value), None)

    async def async_select_option(self, option: str) -> None:
        await self._write((URI_ACTIVE_PROGRAM, PROGRAMS[option]))
