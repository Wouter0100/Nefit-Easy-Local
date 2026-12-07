"""Base entity for the Nefit Easy Local integration."""
from __future__ import annotations

from typing import Any

from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .api import NefitError
from .const import DOMAIN
from .coordinator import NefitCoordinator


class NefitEntity(CoordinatorEntity[NefitCoordinator]):
    _attr_has_entity_name = True
    # Resources that the coordinator must poll for this entity.
    uris: tuple[str, ...] = ()

    def __init__(self, coordinator: NefitCoordinator, key: str) -> None:
        super().__init__(coordinator)
        serial = coordinator.gateway.serial
        self._attr_unique_id = f"{serial}_{key}"
        self._attr_translation_key = key
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, serial)},
            manufacturer="Nefit",
            model="Easy",
            name="Nefit Easy",
            serial_number=serial,
            sw_version=coordinator.firmware,
            hw_version=coordinator.hardware,
        )

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        for uri in self.uris:
            self.coordinator.watch(uri)
            self.async_on_remove(lambda uri=uri: self.coordinator.unwatch(uri))

    @property
    def available(self) -> bool:
        return super().available and bool(self.coordinator.status)

    async def _write(self, *writes: tuple[str, Any]) -> None:
        try:
            await self.coordinator.async_write(*writes)
        except NefitError as err:
            raise HomeAssistantError(str(err)) from err
