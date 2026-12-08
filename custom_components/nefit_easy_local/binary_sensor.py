"""Maintenance and fault flags of the Nefit Easy thermostat."""
from __future__ import annotations

from dataclasses import dataclass

from homeassistant.components.binary_sensor import (
    BinarySensorDeviceClass,
    BinarySensorEntity,
    BinarySensorEntityDescription,
)
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from . import NefitConfigEntry
from .const import (
    URI_CLOSING_VALVE,
    URI_IGNITION,
    URI_MAINTENANCE_REQUEST,
    URI_REFILL_NEEDED,
    URI_SYSTEM_LEAKING,
)
from .coordinator import NefitCoordinator
from .entity import NefitEntity


@dataclass(frozen=True, kw_only=True)
class NefitBinarySensorDescription(BinarySensorEntityDescription):
    uri: str


def _problem(key: str, uri: str, enabled: bool) -> NefitBinarySensorDescription:
    return NefitBinarySensorDescription(
        key=key,
        uri=uri,
        device_class=BinarySensorDeviceClass.PROBLEM,
        entity_category=EntityCategory.DIAGNOSTIC,
        entity_registry_enabled_default=enabled,
    )


BINARY_SENSORS = (
    _problem("maintenance_required", URI_MAINTENANCE_REQUEST, True),
    _problem("refill_needed", URI_REFILL_NEEDED, True),
    _problem("system_leak", URI_SYSTEM_LEAKING, False),
    _problem("ignition_problem", URI_IGNITION, False),
    _problem("gas_valve_problem", URI_CLOSING_VALVE, False),
)


async def async_setup_entry(
    hass: HomeAssistant, entry: NefitConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    coordinator = entry.runtime_data.coordinator
    async_add_entities(NefitBinarySensor(coordinator, description) for description in BINARY_SENSORS)


class NefitBinarySensor(NefitEntity, BinarySensorEntity):
    entity_description: NefitBinarySensorDescription

    def __init__(self, coordinator: NefitCoordinator, description: NefitBinarySensorDescription) -> None:
        super().__init__(coordinator, description.key)
        self.entity_description = description
        self.uris = (description.uri,)

    @property
    def is_on(self) -> bool | None:
        value = self.coordinator.value(self.entity_description.uri)
        return None if value is None else value == "true"
