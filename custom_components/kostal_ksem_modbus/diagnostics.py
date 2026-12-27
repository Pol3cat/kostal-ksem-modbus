"""Diagnostics download."""

from __future__ import annotations

from typing import Any

from homeassistant.core import HomeAssistant

from .coordinator import KsemConfigEntry


async def async_get_config_entry_diagnostics(
    hass: HomeAssistant, entry: KsemConfigEntry
) -> dict[str, Any]:
    """Return diagnostics without host and serial number."""
    coordinator = entry.runtime_data
    return {
        "product": coordinator.identity.product,
        "firmware": coordinator.identity.firmware,
        "options": dict(entry.options),
        "last_update_success": coordinator.last_update_success,
        "unsupported_blocks": sorted(coordinator.unsupported),
        "values": coordinator.data,
    }
