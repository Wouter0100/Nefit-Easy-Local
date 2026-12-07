"""Number entities of the Nefit Easy thermostat."""
from __future__ import annotations

from dataclasses import dataclass

from homeassistant.components.number import NumberEntity, NumberEntityDescription, NumberMode
from homeassistant.const import EntityCategory, UnitOfTemperature, UnitOfTime
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from . import NefitConfigEntry
from .const import URI_SHOWER_TIMER_DURATION, URI_TEMPERATURE_ADJUSTMENT
from .coordinator import NefitCoordinator
from .entity import NefitEntity


@dataclass(frozen=True, kw_only=True)
class NefitNumberDescription(NumberEntityDescription):
    uri: str


# The limits are the minValue and maxValue that the thermostat reports.
NUMBERS = (
    NefitNumberDescription(
        key="temperature_adjustment",
        uri=URI_TEMPERATURE_ADJUSTMENT,
        native_min_value=-2.0,
        native_max_value=2.0,
        native_step=0.1,
        native_unit_of_measurement=UnitOfTemperature.CELSIUS,
        mode=NumberMode.BOX,
        entity_category=EntityCategory.CONFIG,
        entity_registry_enabled_default=False,
    ),
    NefitNumberDescription(
        key="shower_timer_duration",
        uri=URI_SHOWER_TIMER_DURATION,
        native_min_value=5,
        native_max_value=60,
        native_step=1,
        native_unit_of_measurement=UnitOfTime.MINUTES,
        mode=NumberMode.BOX,
        entity_category=EntityCategory.CONFIG,
    ),
)


async def async_setup_entry(
    hass: HomeAssistant, entry: NefitConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    coordinator = entry.runtime_data.coordinator
    async_add_entities(NefitNumber(coordinator, description) for description in NUMBERS)


class NefitNumber(NefitEntity, NumberEntity):
    entity_description: NefitNumberDescription

    def __init__(self, coordinator: NefitCoordinator, description: NefitNumberDescription) -> None:
        super().__init__(coordinator, description.key)
        self.entity_description = description
        self.uris = (description.uri,)

    @property
    def native_value(self) -> float | None:
        value = self.coordinator.value(self.entity_description.uri)
        return float(value) if isinstance(value, (int, float)) else None

    async def async_set_native_value(self, value: float) -> None:
        await self._write((self.entity_description.uri, value))
