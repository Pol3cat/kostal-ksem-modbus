"""Sensors."""

from __future__ import annotations

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.const import (
    PERCENTAGE,
    UnitOfApparentPower,
    UnitOfElectricCurrent,
    UnitOfElectricPotential,
    UnitOfEnergy,
    UnitOfFrequency,
    UnitOfPower,
    UnitOfReactivePower,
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
            if kind == "energy"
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
    ]

CHARGE_MODE = SensorEntityDescription(
    key="charge_mode",
    translation_key="charge_mode",
    device_class=SensorDeviceClass.ENUM,
    options=list(CHARGE_MODES.values()),
    entity_registry_enabled_default=False,
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: KsemConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up sensors."""
    coordinator: KsemCoordinator = entry.runtime_data
    async_add_entities(
        [
            *(KsemSensor(coordinator, description) for description in SENSORS),
            KsemChargeModeSensor(coordinator, CHARGE_MODE),
        ]
    )


class KsemSensor(KsemEntity, SensorEntity):
    """A numeric value of the KSEM."""

    @property
    def native_value(self) -> float | int | None:
        """Return the current value."""
        return self.coordinator.data.get(self.entity_description.key)


class KsemChargeModeSensor(KsemEntity, SensorEntity):
    """Active charging mode of the wallbox."""

    @property
    def native_value(self) -> str | None:
        """Return the mode name."""
        return CHARGE_MODES.get(self.coordinator.data.get(self.entity_description.key))
