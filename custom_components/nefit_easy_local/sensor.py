"""Sensors of the Nefit Easy thermostat."""
from __future__ import annotations

from dataclasses import dataclass

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.const import (
    PERCENTAGE,
    EntityCategory,
    UnitOfEnergy,
    UnitOfPressure,
    UnitOfTemperature,
    UnitOfVolume,
)
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from . import NefitConfigEntry
from .const import (
    URI_CAUSE_CODE,
    URI_DHW_OPERATION_TYPE,
    URI_DISPLAY_CODE,
    URI_OUTDOOR_TEMPERATURE,
    URI_POWER,
    URI_PRESSURE,
    URI_SUPPLY_TEMPERATURE,
    URI_YEAR_TOTAL,
)
from .coordinator import NefitCoordinator
from .entity import NefitEntity

# The thermostat counts energy. This is the natural gas factor (kWh per m3)
# that ha-nefiteasy uses, so the values continue those of that integration.
# The factor is not correct for LPG.
KWH_PER_M3 = 8.125

# uiStatus field BAI -> state
BOILER_STATES = {"CH": "heating", "HW": "hot_water", "No": "idle"}


@dataclass(frozen=True, kw_only=True)
class NefitSensorDescription(SensorEntityDescription):
    """Reads either a field of uiStatus or the value of a resource."""

    status_field: str | None = None
    uri: str | None = None
    numeric: bool = True


def _temperature(key: str, **kwargs) -> NefitSensorDescription:
    return NefitSensorDescription(
        key=key,
        device_class=SensorDeviceClass.TEMPERATURE,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=UnitOfTemperature.CELSIUS,
        **kwargs,
    )


SENSORS = (
    _temperature("room_temperature", status_field="IHT"),
    _temperature("target_temperature", status_field="TSP"),
    _temperature("supply_temperature", uri=URI_SUPPLY_TEMPERATURE),
    _temperature("outdoor_temperature", uri=URI_OUTDOOR_TEMPERATURE),
    NefitSensorDescription(
        key="system_pressure",
        device_class=SensorDeviceClass.PRESSURE,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=UnitOfPressure.BAR,
        uri=URI_PRESSURE,
    ),
    NefitSensorDescription(
        key="burner_power",
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=PERCENTAGE,
        uri=URI_POWER,
    ),
    NefitSensorDescription(
        key="energy_year_total",
        device_class=SensorDeviceClass.ENERGY,
        state_class=SensorStateClass.TOTAL_INCREASING,
        native_unit_of_measurement=UnitOfEnergy.KILO_WATT_HOUR,
        uri=URI_YEAR_TOTAL,
    ),
    NefitSensorDescription(
        key="gas_year_total",
        device_class=SensorDeviceClass.GAS,
        state_class=SensorStateClass.TOTAL_INCREASING,
        native_unit_of_measurement=UnitOfVolume.CUBIC_METERS,
        uri=URI_YEAR_TOTAL,
    ),
    NefitSensorDescription(
        key="boiler_state",
        device_class=SensorDeviceClass.ENUM,
        options=list(BOILER_STATES.values()),
        status_field="BAI",
        numeric=False,
    ),
    NefitSensorDescription(
        key="display_code",
        entity_category=EntityCategory.DIAGNOSTIC,
        entity_registry_enabled_default=False,
        uri=URI_DISPLAY_CODE,
        numeric=False,
    ),
    NefitSensorDescription(
        key="cause_code",
        entity_category=EntityCategory.DIAGNOSTIC,
        entity_registry_enabled_default=False,
        uri=URI_CAUSE_CODE,
        numeric=False,
    ),
    NefitSensorDescription(
        key="hot_water_operation",
        entity_category=EntityCategory.DIAGNOSTIC,
        entity_registry_enabled_default=False,
        uri=URI_DHW_OPERATION_TYPE,
        numeric=False,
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
        if description.uri:
            self.uris = (description.uri,)

    @property
    def native_value(self) -> float | str | None:
        description = self.entity_description
        if description.status_field:
            raw = self.coordinator.status.get(description.status_field)
        else:
            raw = self.coordinator.value(description.uri)
        if raw is None:
            return None
        if description.key == "boiler_state":
            return BOILER_STATES.get(raw)
        if not description.numeric:
            return str(raw).removesuffix(".0")
        try:
            value = float(raw)
        except (TypeError, ValueError):
            return None
        if description.key == "gas_year_total":
            return round(value / KWH_PER_M3, 1)
        return value
