"""Switches of the Nefit Easy thermostat."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from homeassistant.components.switch import SwitchEntity, SwitchEntityDescription
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from . import NefitConfigEntry
from .const import (
    URI_CONTROL,
    URI_DHW_CLOCK,
    URI_DHW_MANUAL,
    URI_FIREPLACE,
    URI_HOLIDAY_MODE,
    URI_LOCK_UI,
    URI_PREHEATING,
    URI_SHOWER_TIMER,
    URI_TODAY_AS_SUNDAY,
    URI_TOMORROW_AS_SUNDAY,
)
from .coordinator import NefitCoordinator
from .entity import NefitEntity


@dataclass(frozen=True, kw_only=True)
class NefitSwitchDescription(SwitchEntityDescription):
    uri: str
    # uiStatus field with the same state; it is read every poll.
    status_field: str | None = None
    on_value: str = "on"
    off_value: str = "off"


SWITCHES = (
    NefitSwitchDescription(key="holiday_mode", uri=URI_HOLIDAY_MODE, status_field="HMD"),
    NefitSwitchDescription(key="fireplace_mode", uri=URI_FIREPLACE, status_field="FPA"),
    NefitSwitchDescription(key="shower_timer", uri=URI_SHOWER_TIMER),
    NefitSwitchDescription(key="today_as_sunday", uri=URI_TODAY_AS_SUNDAY, status_field="DAS"),
    NefitSwitchDescription(key="tomorrow_as_sunday", uri=URI_TOMORROW_AS_SUNDAY, status_field="TAS"),
    NefitSwitchDescription(
        key="weather_dependent",
        uri=URI_CONTROL,
        on_value="weather",
        off_value="room",
        entity_category=EntityCategory.CONFIG,
    ),
    NefitSwitchDescription(
        key="preheating",
        uri=URI_PREHEATING,
        entity_category=EntityCategory.CONFIG,
    ),
    NefitSwitchDescription(
        key="lock_ui",
        uri=URI_LOCK_UI,
        on_value="true",
        off_value="false",
        entity_category=EntityCategory.CONFIG,
    ),
)


async def async_setup_entry(
    hass: HomeAssistant, entry: NefitConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    coordinator = entry.runtime_data.coordinator
    entities: list[SwitchEntity] = [NefitSwitch(coordinator, description) for description in SWITCHES]
    entities.append(NefitHotWaterSwitch(coordinator))
    async_add_entities(entities)


class NefitSwitch(NefitEntity, SwitchEntity):
    entity_description: NefitSwitchDescription

    def __init__(self, coordinator: NefitCoordinator, description: NefitSwitchDescription) -> None:
        super().__init__(coordinator, description.key)
        self.entity_description = description
        if not description.status_field:
            self.uris = (description.uri,)

    @property
    def is_on(self) -> bool | None:
        description = self.entity_description
        if description.status_field:
            value = self.coordinator.status.get(description.status_field)
        else:
            value = self.coordinator.value(description.uri)
        return None if value is None else value == description.on_value

    async def async_turn_on(self, **kwargs: Any) -> None:
        await self._write((self.entity_description.uri, self.entity_description.on_value))

    async def async_turn_off(self, **kwargs: Any) -> None:
        await self._write((self.entity_description.uri, self.entity_description.off_value))


class NefitHotWaterSwitch(NefitEntity, SwitchEntity):
    """Hot water. The thermostat keeps one setting per user mode."""

    def __init__(self, coordinator: NefitCoordinator) -> None:
        super().__init__(coordinator, "hot_water")

    @property
    def is_on(self) -> bool | None:
        value = self.coordinator.status.get("DHW")
        return None if value is None else value == "on"

    def _uri(self) -> str:
        return URI_DHW_CLOCK if self.coordinator.status.get("UMD") == "clock" else URI_DHW_MANUAL

    async def async_turn_on(self, **kwargs: Any) -> None:
        await self._write((self._uri(), "on"))

    async def async_turn_off(self, **kwargs: Any) -> None:
        await self._write((self._uri(), "off"))
