"""Sensors of the Nefit Easy thermostat."""
from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.const import UnitOfPressure, UnitOfTemperature
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from . import NefitConfigEntry
from .const import URI_OUTDOOR_TEMPERATURE, URI_PRESSURE, URI_SUPPLY_TEMPERATURE
from .coordinator import NefitCoordinator
from .entity import NefitEntity

BOILER_STATES = {"CH": "heating", "HW": "hot_water", "No": "idle"}


def _status(field: str) -> Callable[[NefitCoordinator], float | None]:
    def read(coordinator: NefitCoordinator) -> float | None:
        try:
            return float(coordinator.status[field])
        except (KeyError, ValueError):
            return None

    return read


def _resource(uri: str) -> Callable[[NefitCoordinator], float | None]:
    def read(coordinator: NefitCoordinator) -> float | None:
        obj = (coordinator.data or {}).get(uri) or {}
        # A sensor that the thermostat cannot read reports status "error".
        if obj.get("status", "ok") != "ok" or not isinstance(obj.get("value"), (int, float)):
            return None
        return float(obj["value"])

    return read


@dataclass(frozen=True, kw_only=True)
class NefitSensorDescription(SensorEntityDescription):
    value_fn: Callable[[NefitCoordinator], float | str | None]


def _temperature(key: str, value_fn: Callable) -> NefitSensorDescription:
    return NefitSensorDescription(
        key=key,
        translation_key=key,
        device_class=SensorDeviceClass.TEMPERATURE,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=UnitOfTemperature.CELSIUS,
        value_fn=value_fn,
    )


SENSORS = (
    _temperature("room_temperature", _status("IHT")),
    _temperature("target_temperature", _status("TSP")),
    _temperature("supply_temperature", _resource(URI_SUPPLY_TEMPERATURE)),
    _temperature("outdoor_temperature", _resource(URI_OUTDOOR_TEMPERATURE)),
    NefitSensorDescription(
        key="system_pressure",
        translation_key="system_pressure",
        device_class=SensorDeviceClass.PRESSURE,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=UnitOfPressure.BAR,
        value_fn=_resource(URI_PRESSURE),
    ),
    NefitSensorDescription(
        key="boiler_state",
        translation_key="boiler_state",
        device_class=SensorDeviceClass.ENUM,
        options=list(BOILER_STATES.values()),
        value_fn=lambda c: BOILER_STATES.get(c.status.get("BAI", "")),
    ),
)


async def async_setup_entry(
    hass: HomeAssistant, entry: NefitConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    coordinator = entry.runtime_data.coordinator
    async_add_entities(NefitSensor(coordinator, description) for description in SENSORS)


class NefitSensor(NefitEntity, SensorEntity):
    entity_description: NefitSensorDescription

    def __init__(self, coordinator: NefitCoordinator, description: NefitSensorDescription) -> None:
        super().__init__(coordinator, description.key)
        self.entity_description = description

    @property
    def native_value(self) -> float | str | None:
        return self.entity_description.value_fn(self.coordinator)
