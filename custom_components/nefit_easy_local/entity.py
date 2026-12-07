"""Base entity for the Nefit Easy Local integration."""
from __future__ import annotations

from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN
from .coordinator import NefitCoordinator


class NefitEntity(CoordinatorEntity[NefitCoordinator]):
    _attr_has_entity_name = True

    def __init__(self, coordinator: NefitCoordinator, key: str) -> None:
        super().__init__(coordinator)
        serial = coordinator.gateway.serial
        self._attr_unique_id = f"{serial}_{key}"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, serial)},
            manufacturer="Nefit",
            model="Easy",
            name="Nefit Easy",
            serial_number=serial,
            sw_version=coordinator.firmware,
        )
