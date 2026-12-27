"""Shared entity code."""

from __future__ import annotations

from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.entity import EntityDescription
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN, MANUFACTURER
from .coordinator import KsemCoordinator


class KsemEntity(CoordinatorEntity[KsemCoordinator]):
    """Base class for all KSEM entities."""

    _attr_has_entity_name = True

    def __init__(
        self, coordinator: KsemCoordinator, description: EntityDescription
    ) -> None:
        super().__init__(coordinator)
        self.entity_description = description
        entry_id = coordinator.config_entry.entry_id
        identity = coordinator.identity
        self._attr_unique_id = f"{entry_id}_{description.key}"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, entry_id)},
            manufacturer=MANUFACTURER,
            model=identity.product or "KOSTAL Smart Energy Meter",
            name="KSEM",
            serial_number=identity.serial,
            sw_version=str(identity.firmware) if identity.firmware else None,
        )

    @property
    def available(self) -> bool:
        """Values the device does not provide are unavailable."""
        return super().available and self.entity_description.key in self.coordinator.data
