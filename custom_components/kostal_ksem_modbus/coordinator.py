"""Device access and polling."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import timedelta
import logging
import time

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_HOST, CONF_PORT, CONF_SCAN_INTERVAL
from homeassistant.core import HomeAssistant
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .const import (
    CONF_UNIT_ID,
    DEFAULT_SCAN_INTERVAL,
    DOMAIN,
    ENERGY_INTERVAL,
    UNSUPPORTED_RETRY,
)
from .modbus import KsemConnectionError, KsemModbusError, ModbusTcpClient
from .registers import FAST_BLOCKS, SLOW_BLOCKS, Block

_LOGGER = logging.getLogger(__name__)

type KsemConfigEntry = ConfigEntry[KsemCoordinator]
type Values = dict[str, float | int | None]


@dataclass(frozen=True, slots=True)
class DeviceIdentity:
    """Identification registers of the device."""

    serial: str | None = None
    product: str | None = None
    firmware: int | None = None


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
        self._energy: Values = {}
        self._energy_read_at: float | None = None

    async def _async_setup(self) -> None:
        try:
            self.identity = await read_identity(self.client)
        except (KsemConnectionError, KsemModbusError) as err:
            raise UpdateFailed(str(err)) from err

    async def _async_update_data(self) -> Values:
        try:
            values = await self._read_blocks(FAST_BLOCKS)
            now = time.monotonic()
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
        return values | self._energy

    async def _read_blocks(self, blocks: list[Block]) -> Values:
        values: Values = {}
        for block in blocks:
            rejected_at = self.unsupported.get(block.address)
            if (
                rejected_at is not None
                and time.monotonic() - rejected_at < UNSUPPORTED_RETRY
            ):
                continue
            try:
                words = await self.client.read(block.address, block.count)
            except KsemModbusError as err:
                if not err.unsupported:
                    raise
                if rejected_at is None:
                    _LOGGER.warning(
                        "Registers %s-%s are not provided by this KSEM (%s)",
                        block.address,
                        block.address + block.count - 1,
                        err,
                    )
                self.unsupported[block.address] = time.monotonic()
                continue
            self.unsupported.pop(block.address, None)
            for register in block.registers:
                offset = register.address - block.address
                values[register.key] = register.decode(
                    words[offset : offset + register.size]
                )
        return values
