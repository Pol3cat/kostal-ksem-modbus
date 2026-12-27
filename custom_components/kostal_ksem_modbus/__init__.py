"""KOSTAL Smart Energy Meter via Modbus TCP."""

from __future__ import annotations

from homeassistant.const import Platform
from homeassistant.core import HomeAssistant
from homeassistant.helpers.device_registry import DeviceEntry

from .const import DOMAIN
from .coordinator import KsemConfigEntry, KsemCoordinator

PLATFORMS = [Platform.BINARY_SENSOR, Platform.SENSOR]


async def async_setup_entry(hass: HomeAssistant, entry: KsemConfigEntry) -> bool:
    """Set up a KSEM."""
    coordinator = KsemCoordinator(hass, entry)
    try:
        await coordinator.async_config_entry_first_refresh()
    except BaseException:
        await coordinator.client.close()
        raise
    entry.runtime_data = coordinator
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


async def async_unload_entry(hass: HomeAssistant, entry: KsemConfigEntry) -> bool:
    """Unload a KSEM."""
    if unloaded := await hass.config_entries.async_unload_platforms(entry, PLATFORMS):
        await entry.runtime_data.client.close()
    return unloaded


async def async_remove_config_entry_device(
    hass: HomeAssistant, entry: KsemConfigEntry, device: DeviceEntry
) -> bool:
    """Allow removing equipment that is no longer configured in the KSEM."""
    present = {(DOMAIN, entry.entry_id)} | {
        (DOMAIN, f"{entry.entry_id}_{item.key}")
        for item in entry.runtime_data.equipment
    }
    return not device.identifiers & present
