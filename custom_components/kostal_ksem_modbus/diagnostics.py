"""Diagnostics download."""

from __future__ import annotations

from typing import Any

from homeassistant.core import HomeAssistant

from .coordinator import KsemConfigEntry, KsemCoordinator


def _anonymous(coordinator: KsemCoordinator, key: str) -> str:
    """Replace the wallbox serial number in a key by the wallbox number."""
    for item in coordinator.equipment:
        if key.startswith(f"{item.key}_"):
            return f"{item.kind}{item.number}_{key.removeprefix(f'{item.key}_')}"
    return key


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
        "equipment": [
            {
                "kind": item.kind,
                "number": item.number,
                "address": item.base,
                "phase": item.phase,
                "model": item.model,
                "manufacturer": item.manufacturer,
            }
            for item in coordinator.equipment
        ],
        "unsupported_blocks": sorted(coordinator.unsupported),
        "values": {
            _anonymous(coordinator, key): value
            for key, value in coordinator.data.items()
        },
    }
