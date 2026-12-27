"""Sensors."""

from __future__ import annotations

from dataclasses import dataclass

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.const import (
    PERCENTAGE,
    EntityCategory,
    UnitOfApparentPower,
    UnitOfElectricCurrent,
    UnitOfElectricPotential,
    UnitOfEnergy,
    UnitOfFrequency,
    UnitOfPower,
    UnitOfReactiveEnergy,
    UnitOfReactivePower,
    UnitOfTime,
)
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .coordinator import KsemConfigEntry, KsemCoordinator
from .entity import KsemEntity

PARALLEL_UPDATES = 0

CHARGE_MODES = {
    0: "none",
    1: "lock",
    2: "power",
    3: "solar_pure",
    4: "solar_plus",
}

# 0 means unknown and is left out: Home Assistant has its own state for that.
SUBMETER_CLASSES = {1: "consumer", 2: "producer", 3: "hybrid"}

WALLBOX_STATES = {
    1: "no_vehicle",
    2: "finished_released",
    3: "finished_not_released",
    10: "charging",
    11: "probing",
    12: "paused_by_control",
    13: "paused_externally",
    14: "paused_manually",
    15: "waiting_to_charge",
    16: "waiting_to_probe",
    17: "locked",
    20: "evse_error",
    21: "communication_error",
    22: "control_error",
    23: "paused",
    24: "error",
}

KILO_VOLT_AMPERE_HOUR = "kVAh"  # Home Assistant has no constant for it
ENERGY_KINDS = ("energy", "reactive_energy", "apparent_energy")

# device class, unit, display precision
KINDS = {
    "power": (SensorDeviceClass.POWER, UnitOfPower.WATT, 0),
    "reactive": (
        SensorDeviceClass.REACTIVE_POWER,
        UnitOfReactivePower.VOLT_AMPERE_REACTIVE,
        0,
    ),
    "apparent": (SensorDeviceClass.APPARENT_POWER, UnitOfApparentPower.VOLT_AMPERE, 0),
    "voltage": (SensorDeviceClass.VOLTAGE, UnitOfElectricPotential.VOLT, 1),
    "current": (SensorDeviceClass.CURRENT, UnitOfElectricCurrent.AMPERE, 2),
    "frequency": (SensorDeviceClass.FREQUENCY, UnitOfFrequency.HERTZ, 2),
    "factor": (SensorDeviceClass.POWER_FACTOR, None, 2),
    "battery": (SensorDeviceClass.BATTERY, PERCENTAGE, 0),
    "energy": (SensorDeviceClass.ENERGY, UnitOfEnergy.KILO_WATT_HOUR, 1),
    "reactive_energy": (
        SensorDeviceClass.REACTIVE_ENERGY,
        UnitOfReactiveEnergy.KILO_VOLT_AMPERE_REACTIVE_HOUR,
        1,
    ),
    "apparent_energy": (None, KILO_VOLT_AMPERE_HOUR, 1),
    "duration": (SensorDeviceClass.DURATION, UnitOfTime.SECONDS, 0),
}


def _sensor(
    key: str, kind: str, enabled: bool = True, phase: int | None = None
) -> SensorEntityDescription:
    device_class, unit, precision = KINDS[kind]
    return SensorEntityDescription(
        key=f"{key}_l{phase}" if phase else key,
        translation_key=f"{key}_phase" if phase else key,
        translation_placeholders={"phase": f"L{phase}"} if phase else None,
        device_class=device_class,
        native_unit_of_measurement=unit,
        suggested_display_precision=precision,
        state_class=(
            SensorStateClass.TOTAL_INCREASING
            if kind in ENERGY_KINDS
            else SensorStateClass.MEASUREMENT
        ),
        entity_registry_enabled_default=enabled,
    )


SENSORS: list[SensorEntityDescription] = [
    # Measured at the meter
    _sensor("active_power", "power"),
    _sensor("active_power_import", "power"),
    _sensor("active_power_export", "power"),
    _sensor("active_energy_import", "energy"),
    _sensor("active_energy_export", "energy"),
    _sensor("frequency", "frequency"),
    _sensor("power_factor", "factor"),
    _sensor("reactive_power_import", "reactive", False),
    _sensor("reactive_power_export", "reactive", False),
    _sensor("apparent_power_import", "apparent", False),
    _sensor("apparent_power_export", "apparent", False),
    _sensor("reactive_energy_import", "reactive_energy", False),
    _sensor("reactive_energy_export", "reactive_energy", False),
    _sensor("apparent_energy_import", "apparent_energy", False),
    _sensor("apparent_energy_export", "apparent_energy", False),
    # Calculated by the energy manager in the KSEM
    _sensor("flow_home_power", "power"),
    _sensor("flow_pv_power", "power"),
    _sensor("flow_inverter_ac_power", "power"),
    _sensor("flow_battery_power", "power"),
    _sensor("flow_battery_soc", "battery"),
    _sensor("flow_home_from_pv", "power"),
    _sensor("flow_home_from_battery", "power"),
    _sensor("flow_home_from_grid", "power"),
    _sensor("flow_grid_power", "power", False),
    _sensor("inverter_control_power", "power", False),
    _sensor("wallbox_power", "power", False),
    _sensor("wallbox_from_pv", "power", False),
    _sensor("wallbox_from_battery", "power", False),
    _sensor("wallbox_from_grid", "power", False),
]
for _number in (1, 2, 3):
    SENSORS += [
        _sensor("active_power", "power", phase=_number),
        _sensor("voltage", "voltage", phase=_number),
        _sensor("current", "current", phase=_number),
        _sensor("active_power_import", "power", False, _number),
        _sensor("active_power_export", "power", False, _number),
        _sensor("reactive_power_import", "reactive", False, _number),
        _sensor("reactive_power_export", "reactive", False, _number),
        _sensor("apparent_power_import", "apparent", False, _number),
        _sensor("apparent_power_export", "apparent", False, _number),
        _sensor("power_factor", "factor", False, _number),
        _sensor("active_energy_import", "energy", False, _number),
        _sensor("active_energy_export", "energy", False, _number),
        _sensor("reactive_energy_import", "reactive_energy", False, _number),
        _sensor("reactive_energy_export", "reactive_energy", False, _number),
        _sensor("apparent_energy_import", "apparent_energy", False, _number),
        _sensor("apparent_energy_export", "apparent_energy", False, _number),
    ]


@dataclass(frozen=True, kw_only=True)
class KsemEnumDescription(SensorEntityDescription):
    """A register whose numbers stand for named states."""

    states: dict[int, str]


def _enum(
    key: str,
    states: dict[int, str],
    enabled: bool = True,
    category: EntityCategory | None = None,
) -> KsemEnumDescription:
    return KsemEnumDescription(
        key=key,
        translation_key=key,
        device_class=SensorDeviceClass.ENUM,
        options=list(states.values()),
        states=states,
        entity_category=category,
        entity_registry_enabled_default=enabled,
    )


CHARGE_MODE = _enum("charge_mode", CHARGE_MODES, False)

SUBMETER_SENSORS: list[SensorEntityDescription] = [
    _sensor("sub_power_import", "power"),
    _sensor("sub_power_export", "power"),
    _sensor("sub_energy_import", "energy"),
    _sensor("sub_energy_export", "energy"),
    _sensor("sub_current", "current"),
    _sensor("sub_voltage", "voltage"),
    _sensor("sub_power_factor", "factor", False),
    _sensor("sub_apparent_power_import", "apparent", False),
    _sensor("sub_apparent_power_export", "apparent", False),
    _sensor("sub_apparent_energy_import", "apparent_energy", False),
    _sensor("sub_apparent_energy_export", "apparent_energy", False),
    _enum("sub_class", SUBMETER_CLASSES, False, EntityCategory.DIAGNOSTIC),
]

WALLBOX_SENSORS: list[SensorEntityDescription] = [
    _enum("wb_status", WALLBOX_STATES),
    _sensor("wb_power", "power"),
    _sensor("wb_session_energy", "energy"),
    _sensor("wb_session_duration", "duration"),
    _sensor("wb_max_current", "current", False),
    SensorEntityDescription(
        key="wb_error_code",
        translation_key="wb_error_code",
        entity_category=EntityCategory.DIAGNOSTIC,
        entity_registry_enabled_default=False,
    ),
]
for _number in (1, 2, 3):
    WALLBOX_SENSORS += [
        _sensor("wb_current", "current", phase=_number),
        _sensor("wb_current_limit", "current", False, _number),
    ]

EQUIPMENT_SENSORS = {
    "group": SUBMETER_SENSORS,
    "sensor": SUBMETER_SENSORS,
    "wallbox": WALLBOX_SENSORS,
}


async def async_setup_entry(
    hass: HomeAssistant,
    entry: KsemConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up sensors for everything this KSEM provides."""
    coordinator: KsemCoordinator = entry.runtime_data
    wanted = [(description, None) for description in [*SENSORS, CHARGE_MODE]]
    for item in coordinator.equipment:
        wanted += [(description, item) for description in EQUIPMENT_SENSORS[item.kind]]
    async_add_entities(
        KsemSensor(coordinator, description, item)
        for description, item in wanted
        if (f"{item.key}_" if item else "") + description.key in coordinator.data
    )


class KsemSensor(KsemEntity, SensorEntity):
    """A value of the KSEM or of equipment connected to it."""

    @property
    def native_value(self) -> float | int | str | None:
        """Return the current value."""
        value = self.coordinator.data.get(self._key)
        if isinstance(self.entity_description, KsemEnumDescription):
            return self.entity_description.states.get(value)
        return value
