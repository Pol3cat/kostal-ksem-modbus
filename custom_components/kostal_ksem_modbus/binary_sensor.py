"""Binary sensors."""

from __future__ import annotations

from homeassistant.components.binary_sensor import (
    BinarySensorEntity,
    BinarySensorEntityDescription,
)
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .coordinator import KsemConfigEntry
from .entity import KsemEntity

PARALLEL_UPDATES = 0

# KOSTAL calls the register "Curtailment active" but does not document its values.
# On a real device it was permanently set although no power limit was active.
CURTAILMENT = BinarySensorEntityDescription(
    key="curtailment_active",
    translation_key="curtailment_active",
    entity_registry_enabled_default=False,
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: KsemConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up binary sensors."""
    if CURTAILMENT.key in entry.runtime_data.data:
        async_add_entities([KsemBinarySensor(entry.runtime_data, CURTAILMENT)])


class KsemBinarySensor(KsemEntity, BinarySensorEntity):
    """A yes/no value of the KSEM."""

    @property
    def is_on(self) -> bool | None:
        """Return True for any non-zero register value."""
        value = self.coordinator.data.get(self._key)
        return None if value is None else bool(value)
