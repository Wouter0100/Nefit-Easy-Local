"""Climate entity of the Nefit Easy thermostat."""
from __future__ import annotations

from typing import Any

from homeassistant.components.climate import (
    ClimateEntity,
    ClimateEntityFeature,
    HVACAction,
    HVACMode,
)
from homeassistant.const import ATTR_TEMPERATURE, UnitOfTemperature
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from . import NefitConfigEntry
from .const import (
    URI_MANUAL_SETPOINT,
    URI_OVERRIDE_STATUS,
    URI_OVERRIDE_TEMPERATURE,
    URI_USER_MODE,
)
from .coordinator import NefitCoordinator
from .entity import NefitEntity

PRESET_MANUAL = "manual"
PRESET_CLOCK = "clock"

# Home Assistant renamed the climate temperature properties to native_* and
# warns about the old names. Older releases know only the old names.
_NATIVE = "native_" if hasattr(ClimateEntity, "native_target_temperature") else ""


async def async_setup_entry(
    hass: HomeAssistant, entry: NefitConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    async_add_entities([NefitClimate(entry.runtime_data.coordinator)])


def _float(value: str | None) -> float | None:
    try:
        return float(value)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return None


class NefitClimate(NefitEntity, ClimateEntity):
    _attr_name = None
    locals()[f"_attr_{_NATIVE}temperature_unit"] = UnitOfTemperature.CELSIUS
    _attr_hvac_modes = [HVACMode.HEAT]
    _attr_hvac_mode = HVACMode.HEAT
    # The preset values are the values of the uiStatus field UMD.
    _attr_preset_modes = [PRESET_MANUAL, PRESET_CLOCK]
    _attr_supported_features = (
        ClimateEntityFeature.TARGET_TEMPERATURE | ClimateEntityFeature.PRESET_MODE
    )
    _attr_target_temperature_step = 0.5
    _attr_min_temp = 5.0
    _attr_max_temp = 30.0

    def __init__(self, coordinator: NefitCoordinator) -> None:
        super().__init__(coordinator, "thermostat")

    def _current_temperature(self) -> float | None:
        return _float(self.coordinator.status.get("IHT"))

    def _target_temperature(self) -> float | None:
        return _float(self.coordinator.status.get("TSP"))

    locals()[f"{_NATIVE}current_temperature"] = property(_current_temperature)
    locals()[f"{_NATIVE}target_temperature"] = property(_target_temperature)

    @property
    def preset_mode(self) -> str | None:
        mode = self.coordinator.status.get("UMD")
        return mode if mode in self._attr_preset_modes else None

    @property
    def hvac_action(self) -> HVACAction | None:
        # BAI is the boiler indicator: CH = central heating, HW = hot water, No = idle.
        return HVACAction.HEATING if self.coordinator.status.get("BAI") == "CH" else HVACAction.IDLE

    async def async_set_temperature(self, **kwargs: Any) -> None:
        temperature = float(kwargs[ATTR_TEMPERATURE])
        writes: list[tuple[str, Any]] = [(URI_MANUAL_SETPOINT, temperature)]
        if self.preset_mode == PRESET_CLOCK:
            # In clock mode the setpoint is a temporary override of the program.
            writes += [(URI_OVERRIDE_STATUS, "on"), (URI_OVERRIDE_TEMPERATURE, temperature)]
        await self._write(*writes)

    async def async_set_preset_mode(self, preset_mode: str) -> None:
        await self._write((URI_USER_MODE, preset_mode))

    async def async_set_hvac_mode(self, hvac_mode: HVACMode) -> None:
        """Heat is the only mode; nothing to do."""
