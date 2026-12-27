"""Register map of the KSEM.

Source: KOSTAL "Interface Description MODBUS" for KSEM G1/G2 (software 2.6.0).
All values are big-endian. Registers missing in the specification must not be
requested, so blocks never span a gap.
"""

from __future__ import annotations

from dataclasses import dataclass

from .const import MAX_PLAUSIBLE_POWER
from .modbus import MAX_REGISTERS


@dataclass(frozen=True, slots=True)
class Register:
    """A single data point."""

    key: str
    address: int
    size: int
    scale: float = 1
    signed: bool = False
    is_power: bool = False

    def decode(self, words: list[int]) -> float | int | None:
        """Convert raw registers to a scaled value."""
        raw = 0
        for word in words:
            raw = raw << 16 | word
        if self.signed and raw >> (self.size * 16 - 1):
            raw -= 1 << (self.size * 16)
        value = raw if self.scale == 1 else round(raw * self.scale, 4)
        if self.is_power and abs(value) > MAX_PLAUSIBLE_POWER:
            return None
        return value


@dataclass(frozen=True, slots=True)
class Block:
    """Adjacent registers that are read in one request."""

    address: int
    count: int
    registers: tuple[Register, ...]


def _phase(base: int, suffix: str) -> list[Register]:
    return [
        Register(f"active_power_import{suffix}", base, 2, 0.1, is_power=True),
        Register(f"active_power_export{suffix}", base + 2, 2, 0.1, is_power=True),
        Register(f"reactive_power_import{suffix}", base + 4, 2, 0.1, is_power=True),
        Register(f"reactive_power_export{suffix}", base + 6, 2, 0.1, is_power=True),
        Register(f"apparent_power_import{suffix}", base + 16, 2, 0.1, is_power=True),
        Register(f"apparent_power_export{suffix}", base + 18, 2, 0.1, is_power=True),
    ]


def _energy(base: int, suffix: str) -> list[Register]:
    # 0.1 Wh per count, reported in kWh
    return [
        Register(f"active_energy_import{suffix}", base, 4, 0.0001),
        Register(f"active_energy_export{suffix}", base + 4, 4, 0.0001),
        Register(f"reactive_energy_import{suffix}", base + 8, 4, 0.0001),
        Register(f"reactive_energy_export{suffix}", base + 12, 4, 0.0001),
        Register(f"apparent_energy_import{suffix}", base + 32, 4, 0.0001),
        Register(f"apparent_energy_export{suffix}", base + 36, 4, 0.0001),
    ]


INSTANT: list[Register] = [
    *_phase(0, ""),
    Register("power_factor", 24, 2, 0.001, signed=True),
    Register("frequency", 26, 2, 0.001),
]
for _number, _base in ((1, 40), (2, 80), (3, 120)):
    INSTANT += [
        *_phase(_base, f"_l{_number}"),
        Register(f"current_l{_number}", _base + 20, 2, 0.001),
        Register(f"voltage_l{_number}", _base + 22, 2, 0.001),
        Register(f"power_factor_l{_number}", _base + 24, 2, 0.001, signed=True),
    ]

ENERGY: list[Register] = [
    *_energy(512, ""),
    *_energy(592, "_l1"),
    *_energy(672, "_l2"),
    *_energy(752, "_l3"),
]

ENERGY_FLOW: list[Register] = [
    Register("flow_grid_power", 40972, 2, signed=True, is_power=True),
    Register("flow_inverter_ac_power", 40974, 2, signed=True, is_power=True),
    Register("flow_pv_power", 40976, 2, signed=True, is_power=True),
    Register("flow_home_power", 40982, 2, signed=True, is_power=True),
    Register("flow_battery_power", 40984, 2, signed=True, is_power=True),
    Register("flow_battery_soc", 40986, 1),
    Register("flow_home_from_pv", 40988, 2, is_power=True),
    Register("flow_home_from_battery", 40990, 2, is_power=True),
    Register("flow_home_from_grid", 40992, 2, is_power=True),
    Register("charge_mode", 40994, 1),
    Register("wallbox_power", 40996, 2, is_power=True),
    Register("wallbox_from_pv", 40998, 2, is_power=True),
    Register("wallbox_from_battery", 41000, 2, is_power=True),
    Register("wallbox_from_grid", 41002, 2, is_power=True),
    Register("inverter_control_power", 41010, 2, is_power=True),
    Register("curtailment_active", 41012, 1),
]


def build_blocks(registers: list[Register]) -> list[Block]:
    """Group registers that touch each other into single requests."""
    groups: list[list[Register]] = []
    for register in sorted(registers, key=lambda item: item.address):
        if groups:
            first, last = groups[-1][0], groups[-1][-1]
            if (
                last.address + last.size == register.address
                and register.address + register.size - first.address <= MAX_REGISTERS
            ):
                groups[-1].append(register)
                continue
        groups.append([register])
    return [
        Block(
            group[0].address,
            group[-1].address + group[-1].size - group[0].address,
            tuple(group),
        )
        for group in groups
    ]


FAST_BLOCKS = build_blocks(INSTANT + ENERGY_FLOW)
SLOW_BLOCKS = build_blocks(ENERGY)

# Optional equipment. Addresses are offsets to the start of the equipment's area.
GROUP_COUNT = 61312
GROUP_BASE = 59392
GROUP_MAX = 48
SENSOR_COUNT = 65280
SENSOR_BASE = 61440
SENSOR_MAX = 96
SUBMETER_SIZE = 40
WALLBOX_BASE = 49152
WALLBOX_SIZE = 130
WALLBOX_MAX = 78


_SUBMETER: list[Register] = [
    Register("sub_energy_import", 9, 4, 0.001),
    Register("sub_energy_export", 13, 4, 0.001),
    Register("sub_apparent_energy_import", 17, 4, 0.001),
    Register("sub_apparent_energy_export", 21, 4, 0.001),
    Register("sub_power_import", 25, 2, 0.001, is_power=True),
    Register("sub_power_export", 27, 2, 0.001, is_power=True),
    Register("sub_apparent_power_import", 29, 2, 0.001, is_power=True),
    Register("sub_apparent_power_export", 31, 2, 0.001, is_power=True),
    Register("sub_current", 33, 2, 0.001),
    Register("sub_power_factor", 37, 2, 0.001, signed=True),
    Register("sub_class", 39, 1),
]

EQUIPMENT_REGISTERS: dict[str, list[Register]] = {
    "group": _SUBMETER,
    "sensor": [*_SUBMETER, Register("sub_voltage", 35, 2, 0.001)],
    "wallbox": [
        Register("wb_status", 48, 1),
        Register("wb_error_code", 50, 4),
        Register("wb_max_current", 64, 2, 0.001),
        Register("wb_current_l1", 66, 2, 0.001),
        Register("wb_current_l2", 68, 2, 0.001),
        Register("wb_current_l3", 70, 2, 0.001),
        Register("wb_current_limit_l1", 72, 2, 0.001),
        Register("wb_current_limit_l2", 74, 2, 0.001),
        Register("wb_current_limit_l3", 76, 2, 0.001),
        Register("wb_power", 94, 4, 0.001, is_power=True),
        Register("wb_session_energy", 102, 4, 0.000001),
        Register("wb_session_duration", 106, 4),
    ],
}
EQUIPMENT_BLOCKS = {
    kind: build_blocks(registers) for kind, registers in EQUIPMENT_REGISTERS.items()
}
