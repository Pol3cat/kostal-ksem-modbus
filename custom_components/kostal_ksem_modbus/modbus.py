"""Minimal read-only Modbus TCP client (function code 0x03 only).

It is self-contained so that it cannot clash with the pymodbus version that
Home Assistant pins, and it has no code path that writes to the device.
"""

from __future__ import annotations

import asyncio
import struct

READ_HOLDING_REGISTERS = 0x03
MAX_REGISTERS = 125


class KsemConnectionError(Exception):
    """The device could not be reached or answered with garbage."""


class KsemModbusError(Exception):
    """The device answered with a Modbus exception."""

    def __init__(self, code: int) -> None:
        super().__init__(f"Modbus exception 0x{code:02X}")
        self.code = code

    @property
    def unsupported(self) -> bool:
        """Return True if the device does not offer the requested registers."""
        return self.code in (0x01, 0x02, 0x03)


class ModbusTcpClient:
    """Persistent Modbus TCP connection that runs one request at a time."""

    def __init__(self, host: str, port: int, unit_id: int, timeout: float = 5) -> None:
        self._host = host
        self._port = port
        self._unit_id = unit_id
        self._timeout = timeout
        self._reader: asyncio.StreamReader | None = None
        self._writer: asyncio.StreamWriter | None = None
        self._transaction = 0
        self._lock = asyncio.Lock()

    async def read(self, address: int, count: int) -> list[int]:
        """Read holding registers, reconnecting once if the connection was dropped."""
        if not 1 <= count <= MAX_REGISTERS:
            raise ValueError(f"Invalid register count {count}")
        async with self._lock:
            reused = self._writer is not None
            try:
                return await self._request(address, count)
            except KsemConnectionError:
                if not reused:
                    raise
            return await self._request(address, count)

    async def close(self) -> None:
        """Close the connection."""
        async with self._lock:
            self._drop()

    def _drop(self) -> None:
        if self._writer is not None:
            self._writer.close()
        self._reader = self._writer = None

    async def _request(self, address: int, count: int) -> list[int]:
        done = False
        try:
            async with asyncio.timeout(self._timeout):
                result = await self._exchange(address, count)
            done = True
            return result
        except KsemModbusError:
            done = True  # A Modbus exception is a complete, valid answer.
            raise
        except (OSError, TimeoutError, asyncio.IncompleteReadError) as err:
            raise KsemConnectionError(
                f"No answer from {self._host}:{self._port}: {err or type(err).__name__}"
            ) from err
        finally:
            # Also covers cancellation: a late answer must not reach the next request.
            if not done:
                self._drop()

    async def _exchange(self, address: int, count: int) -> list[int]:
        if self._reader is None or self._writer is None:
            self._reader, self._writer = await asyncio.open_connection(
                self._host, self._port
            )
        self._transaction = (self._transaction + 1) & 0xFFFF
        self._writer.write(
            struct.pack(
                ">HHHBBHH",
                self._transaction,
                0,
                6,
                self._unit_id,
                READ_HOLDING_REGISTERS,
                address,
                count,
            )
        )
        await self._writer.drain()

        header = await self._reader.readexactly(7)
        transaction, protocol, length, _unit = struct.unpack(">HHHB", header)
        if transaction != self._transaction or protocol != 0 or not 3 <= length <= 254:
            raise KsemConnectionError("Unexpected Modbus TCP header")
        pdu = await self._reader.readexactly(length - 1)
        if pdu[0] == READ_HOLDING_REGISTERS | 0x80:
            raise KsemModbusError(pdu[1])
        if (
            pdu[0] != READ_HOLDING_REGISTERS
            or pdu[1] != count * 2
            or len(pdu) != count * 2 + 2
        ):
            raise KsemConnectionError("Unexpected Modbus response")
        return list(struct.unpack(f">{count}H", pdu[2:]))
