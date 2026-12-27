"""Device access and polling."""

from __future__ import annotations

import logging
import time
from dataclasses import dataclass
from datetime import timedelta

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_HOST, CONF_PORT, CONF_SCAN_INTERVAL
from homeassistant.core import HomeAssistant
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .const import (
    CONF_UNIT_ID,
    DEFAULT_SCAN_INTERVAL,
    DISCOVERY_INTERVAL,
    DOMAIN,
    ENERGY_INTERVAL,
    UNSUPPORTED_RETRY,
)
from .modbus import KsemConnectionError, KsemModbusError, ModbusTcpClient
from .registers import (
    EQUIPMENT_BLOCKS,
    FAST_BLOCKS,
    GROUP_BASE,
    GROUP_COUNT,
    GROUP_MAX,
    SENSOR_BASE,
    SENSOR_COUNT,
    SENSOR_MAX,
    SLOW_BLOCKS,
    SUBMETER_SIZE,
    WALLBOX_BASE,
    WALLBOX_MAX,
    WALLBOX_SIZE,
    Block,
)

_LOGGER = logging.getLogger(__name__)

type KsemConfigEntry = ConfigEntry[KsemCoordinator]
type Values = dict[str, float | int | None]


@dataclass(frozen=True, slots=True)
class DeviceIdentity:
    """Identification registers of the device."""

    serial: str | None = None
    product: str | None = None
    firmware: int | None = None


@dataclass(frozen=True, slots=True)
class Equipment:
    """A group, current sensor or wallbox configured in the KSEM."""

    kind: str
    key: str
    number: int
    base: int
    label: str | None = None
    serial: str | None = None
    model: str | None = None
    manufacturer: str | None = None
    phase: int | None = None


async def _read_optional(
    client: ModbusTcpClient, address: int, count: int
) -> list[int] | None:
    """Read registers that many devices do not have."""
    try:
        return await client.read(address, count)
    except KsemModbusError as err:
        if not err.unsupported:
            raise
        return None


async def _find_submeters(
    client: ModbusTcpClient, kind: str, count_address: int, base: int, maximum: int
) -> list[Equipment]:
    words = await _read_optional(client, count_address, 1)
    configured = min(words[0], maximum) if words else 0
    found: list[Equipment] = []
    for number in range(maximum):
        if len(found) >= configured:
            break
        start = base + number * SUBMETER_SIZE
        # Offsets 4 to 8 are only specified for sensors.
        head = await _read_optional(client, start, 9 if kind == "sensor" else 4)
        if head is None:
            continue
        if not any(head):  # no label: only count it if it measures something
            body = await _read_optional(client, start + 9, 26)
            if body is None or not any(body):
                continue
        serial = None
        if kind == "sensor" and any(head[4:8]):
            serial = "".join(f"{word:04X}" for word in head[4:8])
        found.append(
            Equipment(
                kind,
                f"{kind}_{number}",
                number + 1,
                start,
                label=_text(head[:4]),
                serial=serial,
                phase=head[8] if kind == "sensor" and head[8] in (1, 2, 3) else None,
            )
        )
    return found


async def _find_wallboxes(client: ModbusTcpClient) -> list[Equipment]:
    found: list[Equipment] = []
    for number in range(WALLBOX_MAX):
        start = WALLBOX_BASE + number * WALLBOX_SIZE
        words = await _read_optional(client, start, 40)
        if words is None or not any(words[:4]):
            break
        serial = _text(words[12:28])
        key = f"wallbox_{serial or number}"
        if any(item.key == key for item in found):
            key = f"wallbox_{number}"
        found.append(
            Equipment(
                "wallbox",
                key,
                number + 1,
                start,
                label=_text(words[8:12]),
                serial=serial,
                model=_text(words[28:32]),
                manufacturer=_text(words[36:40]),
            )
        )
    return found


async def find_equipment(client: ModbusTcpClient) -> list[Equipment]:
    """Find everything that is configured in this particular KSEM."""
    return [
        *await _find_submeters(client, "group", GROUP_COUNT, GROUP_BASE, GROUP_MAX),
        *await _find_submeters(client, "sensor", SENSOR_COUNT, SENSOR_BASE, SENSOR_MAX),
        *await _find_wallboxes(client),
    ]


def _text(words: list[int]) -> str | None:
    data = b"".join(word.to_bytes(2, "big") for word in words)
    return data.split(b"\0")[0].decode("utf-8", "replace").strip() or None


async def read_identity(client: ModbusTcpClient) -> DeviceIdentity:
    """Read the identity block and check that measured values are available."""
    try:
        words = await client.read(8192, 58)
        identity = DeviceIdentity(
            serial=_text(words[36:52]),
            product=_text(words[20:36]),
            firmware=words[3],
        )
    except KsemModbusError as err:
        if not err.unsupported:
            raise
        identity = DeviceIdentity()
    await client.read(FAST_BLOCKS[0].address, FAST_BLOCKS[0].count)
    return identity


class KsemCoordinator(DataUpdateCoordinator[Values]):
    """Polls the KSEM."""

    config_entry: KsemConfigEntry

    def __init__(self, hass: HomeAssistant, entry: KsemConfigEntry) -> None:
        super().__init__(
            hass,
            _LOGGER,
            config_entry=entry,
            name=DOMAIN,
            update_interval=timedelta(
                seconds=entry.options.get(CONF_SCAN_INTERVAL, DEFAULT_SCAN_INTERVAL)
            ),
        )
        self.client = ModbusTcpClient(
            entry.data[CONF_HOST], entry.data[CONF_PORT], entry.data[CONF_UNIT_ID]
        )
        self.identity = DeviceIdentity()
        self.unsupported: dict[int, float] = {}
        self.equipment: list[Equipment] = []
        self._searched_at = 0.0
        self._known_keys: set[str] | None = None
        self._energy: Values = {}
        self._energy_read_at: float | None = None

    async def _async_setup(self) -> None:
        try:
            self.identity = await read_identity(self.client)
            self.equipment = await find_equipment(self.client)
            self._searched_at = time.monotonic()
        except (KsemConnectionError, KsemModbusError) as err:
            raise UpdateFailed(str(err)) from err

    async def _async_update_data(self) -> Values:
        try:
            values = await self._read_blocks(FAST_BLOCKS)
            for item in self.equipment:
                values |= await self._read_blocks(
                    EQUIPMENT_BLOCKS[item.kind], item.base, f"{item.key}_"
                )
            now = time.monotonic()
            changed = False
            if now - self._searched_at >= DISCOVERY_INTERVAL:
                changed = await find_equipment(self.client) != self.equipment
                self._searched_at = now
            if (
                self._energy_read_at is None
                or now - self._energy_read_at >= ENERGY_INTERVAL
            ):
                self._energy = await self._read_blocks(SLOW_BLOCKS)
                self._energy_read_at = now
        except (KsemConnectionError, KsemModbusError) as err:
            raise UpdateFailed(str(err)) from err

        if "active_power_import" not in values:
            raise UpdateFailed("The device does not provide any measured values")

        for suffix in ("", "_l1", "_l2", "_l3"):
            power_in = values.get(f"active_power_import{suffix}")
            power_out = values.get(f"active_power_export{suffix}")
            if power_in is not None and power_out is not None:
                values[f"active_power{suffix}"] = round(power_in - power_out, 1)
        values |= self._energy

        # Entities are created for what the device offers. Reload if that grew.
        if self._known_keys is None:
            self._known_keys = set(values)
        elif changed or not values.keys() <= self._known_keys:
            self._known_keys |= values.keys()
            self.hass.config_entries.async_schedule_reload(self.config_entry.entry_id)
        return values

    async def _read_blocks(
        self, blocks: list[Block], base: int = 0, prefix: str = ""
    ) -> Values:
        values: Values = {}
        for block in blocks:
            address = base + block.address
            rejected_at = self.unsupported.get(address)
            if (
                rejected_at is not None
                and time.monotonic() - rejected_at < UNSUPPORTED_RETRY
            ):
                continue
            try:
                words = await self.client.read(address, block.count)
            except KsemModbusError as err:
                if not err.unsupported:
                    raise
                if rejected_at is None:
                    _LOGGER.info(
                        "Registers %s-%s are not provided by this KSEM (%s)",
                        address,
                        address + block.count - 1,
                        err,
                    )
                self.unsupported[address] = time.monotonic()
                continue
            self.unsupported.pop(address, None)
            for register in block.registers:
                offset = register.address - block.address
                values[prefix + register.key] = register.decode(
                    words[offset : offset + register.size]
                )
        return values
