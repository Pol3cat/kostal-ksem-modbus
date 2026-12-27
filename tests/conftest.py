"""Simulated KSEM on a real TCP socket."""

import asyncio
import struct

import pytest

from custom_components.kostal_ksem_modbus.registers import (
    ENERGY,
    ENERGY_FLOW,
    INSTANT,
)


@pytest.fixture(autouse=True)
def _custom(enable_custom_integrations, socket_enabled):
    yield


class FakeKsem:
    def __init__(self):
        self.regs = {}
        self.functions = set()
        self.port = 0
        self.server = None
        self.writers = []
        for reg in INSTANT + ENERGY + ENERGY_FLOW:
            self.put(reg.address, reg.size, 0)
        for addr in range(8192, 8250):
            self.regs[addr] = 0
        self.regs[8192] = 0x5233
        self.text(8212, "KSEM G2")
        self.text(8228, "SN123")
        self.put(0, 2, 12340)          # 1234.0 W import
        self.put(40, 2, 10000)         # L1 1000 W import
        self.put(82, 2, 2500)          # L2 250 W export
        self.put(26, 2, 49987)
        self.put(62, 2, 233100)
        self.put(24, 2, -950)
        self.put(516, 4, 123456780)    # 12345.678 kWh export
        self.put(40984, 2, -1500)
        self.put(40986, 1, 10)
        self.put(40994, 1, 4)
        self.put(41012, 1, 1)

    def put(self, addr, size, value):
        value &= (1 << size * 16) - 1
        for i in range(size):
            self.regs[addr + i] = value >> (16 * (size - 1 - i)) & 0xFFFF

    def text(self, addr, text):
        raw = text.encode().ljust(32, b"\0")
        for i in range(16):
            self.regs[addr + i] = int.from_bytes(raw[i * 2 : i * 2 + 2], "big")

    def short(self, addr, text):
        raw = text.encode().ljust(8, b"\0")
        for i in range(4):
            self.regs[addr + i] = int.from_bytes(raw[i * 2 : i * 2 + 2], "big")

    async def start(self):
        self.server = await asyncio.start_server(self._serve, "127.0.0.1", self.port)
        self.port = self.server.sockets[0].getsockname()[1]

    def drop_clients(self):
        for writer in self.writers:
            writer.close()
        self.writers.clear()

    async def stop(self):
        self.server.close()
        self.drop_clients()
        await asyncio.sleep(0)

    async def _serve(self, reader, writer):
        self.writers.append(writer)
        try:
            while True:
                data = await reader.readexactly(12)
                tid, _, _, unit, func, addr, count = struct.unpack(">HHHBBHH", data)
                self.functions.add(func)
                span = range(addr, addr + count)
                if all(a in self.regs for a in span):
                    body = b"".join(self.regs[a].to_bytes(2, "big") for a in span)
                    pdu = bytes([func, len(body)]) + body
                else:  # the real device rejects unspecified registers
                    pdu = bytes([func | 0x80, 2])
                writer.write(struct.pack(">HHHB", tid, 0, len(pdu) + 1, unit) + pdu)
        except (asyncio.IncompleteReadError, ConnectionError):
            pass
        finally:
            writer.close()


@pytest.fixture
async def ksem():
    fake = FakeKsem()
    await fake.start()
    yield fake
    await fake.stop()


@pytest.fixture
def mock_bluetooth_adapters():
    """Bluetooth is not used here; replaces a test helper with version conflicts."""
    yield
