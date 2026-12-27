from datetime import timedelta

import voluptuous_serialize
from homeassistant.config_entries import ConfigEntryState
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers import entity_registry as er
from homeassistant.util import dt as dt_util
from pytest_homeassistant_custom_component.common import (
    MockConfigEntry,
    async_fire_time_changed,
)

from custom_components.kostal_ksem_modbus.const import DOMAIN
from custom_components.kostal_ksem_modbus.diagnostics import (
    async_get_config_entry_diagnostics,
)
from custom_components.kostal_ksem_modbus.registers import FAST_BLOCKS, SLOW_BLOCKS


def data(ksem):
    return {"host": "127.0.0.1", "port": ksem.port, "unit_id": 1}


async def setup(hass, ksem):
    entry = MockConfigEntry(domain=DOMAIN, data=data(ksem), unique_id="SN123")
    entry.add_to_hass(hass)
    await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    return entry


def state(hass, entry, key, platform="sensor"):
    entity_id = er.async_get(hass).async_get_entity_id(
        platform, DOMAIN, f"{entry.entry_id}_{key}"
    )
    return hass.states.get(entity_id)


async def refresh(hass, entry):
    await entry.runtime_data.async_refresh()
    await hass.async_block_till_done()


async def test_values(hass, ksem):
    hass.config.language = "de"
    entry = await setup(hass, ksem)
    assert entry.state is ConfigEntryState.LOADED
    expect = {
        "active_power": 1234.0, "active_power_l1": 1000.0, "active_power_l2": -250.0,
        "frequency": 49.987, "voltage_l1": 233.1, "power_factor": -0.95,
        "active_energy_export": 12345.678, "flow_battery_power": -1500,
        "flow_battery_soc": 10,
    }
    for key, value in expect.items():
        assert float(state(hass, entry, key).state) == value, key
    assert state(hass, entry, "active_power_l1").name == "KSEM Netzleistung L1"
    entities = er.async_entries_for_config_entry(er.async_get(hass), entry.entry_id)
    on = [e for e in entities if not e.disabled_by]
    print("ENTITIES", len(entities), "ENABLED", len(on),
          "REQUESTS", len(FAST_BLOCKS), len(SLOW_BLOCKS))
    for e in entities:  # every entity must have a translated name
        assert e.original_name, e.unique_id
    assert ksem.functions == {3}
    assert (await async_get_config_entry_diagnostics(hass, entry))["product"] == "KSEM G2"
    assert await hass.config_entries.async_unload(entry.entry_id)


async def test_all_entities_enabled(hass, ksem, caplog):
    entry = await setup(hass, ksem)
    reg = er.async_get(hass)
    for e in er.async_entries_for_config_entry(reg, entry.entry_id):
        reg.async_update_entity(e.entity_id, disabled_by=None)
    await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    assert state(hass, entry, "charge_mode").state == "solar_plus"
    assert state(hass, entry, "curtailment_active", "binary_sensor").state == "on"
    for e in er.async_entries_for_config_entry(reg, entry.entry_id):
        assert hass.states.get(e.entity_id).state not in ("unknown", "unavailable")
    assert not [r for r in caplog.records if r.levelname in ("ERROR",)]
    await hass.config_entries.async_unload(entry.entry_id)


async def test_energy_flow_missing(hass, ksem):
    for addr in range(40960, 41190):
        ksem.regs.pop(addr, None)
    entry = await setup(hass, ksem)
    assert er.async_get(hass).async_get_entity_id(
        "sensor", DOMAIN, f"{entry.entry_id}_flow_home_power"
    ) is None
    assert float(state(hass, entry, "active_power").state) == 1234
    await hass.config_entries.async_unload(entry.entry_id)


async def test_dropped_connection_and_outage(hass, ksem):
    entry = await setup(hass, ksem)
    ksem.drop_clients()
    await refresh(hass, entry)
    assert float(state(hass, entry, "active_power").state) == 1234
    await ksem.stop()
    await refresh(hass, entry)
    assert state(hass, entry, "active_power").state == "unavailable"
    await ksem.start()
    await refresh(hass, entry)
    assert float(state(hass, entry, "active_power").state) == 1234
    await hass.config_entries.async_unload(entry.entry_id)


async def test_polling_and_implausible_power(hass, ksem):
    entry = await setup(hass, ksem)
    ksem.put(0, 2, 5000)
    ksem.put(40984, 2, 25_000_000)
    async_fire_time_changed(hass, dt_util.utcnow() + timedelta(seconds=10))
    await hass.async_block_till_done(wait_background_tasks=True)
    assert float(state(hass, entry, "active_power").state) == 500
    assert state(hass, entry, "flow_battery_power").state == "unknown"
    await hass.config_entries.async_unload(entry.entry_id)


async def test_flows(hass, ksem):
    init = hass.config_entries.flow.async_init
    conf = hass.config_entries.flow.async_configure
    flow = await init(DOMAIN, context={"source": "user"})
    # the frontend needs a serializable form
    voluptuous_serialize.convert(
        flow["data_schema"], custom_serializer=cv.custom_serializer
    )
    bad = await conf(flow["flow_id"], {**data(ksem), "port": 1})
    assert bad["errors"] == {"base": "cannot_connect"}
    done = await conf(flow["flow_id"], data(ksem))
    assert done["type"] == "create_entry"
    await hass.async_block_till_done()
    entry = done["result"]
    assert entry.unique_id == "SN123"

    again = await init(DOMAIN, context={"source": "user"})
    again = await conf(again["flow_id"], {**data(ksem), "host": "localhost"})
    assert again["reason"] == "already_configured"

    rec = await init(
        DOMAIN, context={"source": "reconfigure", "entry_id": entry.entry_id}
    )
    rec = await conf(rec["flow_id"], {**data(ksem), "host": " 127.0.0.1 ", "unit_id": 2})
    assert rec["reason"] == "reconfigure_successful"
    await hass.async_block_till_done()

    assert entry.data["host"] == "127.0.0.1"

    opt = await hass.config_entries.options.async_init(entry.entry_id)
    await hass.config_entries.options.async_configure(
        opt["flow_id"], {"scan_interval": 10}
    )
    await hass.async_block_till_done()
    assert entry.runtime_data.update_interval == timedelta(seconds=10)
    await hass.config_entries.async_unload(entry.entry_id)


def add_equipment(ksem):
    # two groups with a gap in between; offsets 4 to 8 do not exist
    ksem.put(61312, 1, 2)
    for number, label in ((0, "Haus"), (3, "Pool")):
        base = 59392 + number * 40
        for off in (*range(4), *range(9, 35), 37, 38, 39):
            ksem.regs[base + off] = 0
        ksem.short(base, label)
        ksem.put(base + 9, 4, 1_234_500 + number)
        ksem.put(base + 25, 2, 750_000)
        ksem.put(base + 39, 1, 1)
    # one sensor on phase 2
    ksem.put(65280, 1, 1)
    for off in range(40):
        ksem.regs[61440 + off] = 0
    ksem.short(61440, "Ofen")
    ksem.put(61440 + 4, 4, 0x1122334455667700)
    ksem.put(61440 + 8, 1, 2)
    ksem.put(61440 + 35, 2, 231_500)
    ksem.put(61440 + 39, 1, 1)
    # one wallbox
    for off in range(130):
        ksem.regs[49152 + off] = 0
    ksem.short(49152, "EVSE")
    ksem.short(49152 + 8, "Garage")
    ksem.text(49152 + 12, "WB-SECRET")
    ksem.put(49152 + 48, 1, 10)
    ksem.put(49152 + 66, 2, 15_900)
    ksem.put(49152 + 94, 4, 10_950_000)
    ksem.put(49152 + 102, 4, 7_250_000)


async def test_equipment(hass, ksem, caplog):
    add_equipment(ksem)
    entry = await setup(hass, ksem)
    assert float(state(hass, entry, "group_0_sub_energy_import").state) == 1234.5
    assert float(state(hass, entry, "group_3_sub_power_import").state) == 750
    assert float(state(hass, entry, "sensor_0_sub_voltage").state) == 231.5
    assert state(hass, entry, "sensor_0_sub_voltage").name.startswith("KSEM Ofen L2")
    wb = "wallbox_WB-SECRET_"
    assert state(hass, entry, wb + "wb_status").state == "charging"
    assert float(state(hass, entry, wb + "wb_power").state) == 10950
    assert float(state(hass, entry, wb + "wb_session_energy").state) == 7.25
    assert float(state(hass, entry, wb + "wb_current_l1").state) == 15.9
    diag = await async_get_config_entry_diagnostics(hass, entry)
    assert "SECRET" not in str(diag) and "SN123" not in str(diag)
    assert diag["values"]["wallbox1_wb_power"] == 10950
    reg = er.async_get(hass)
    for e in er.async_entries_for_config_entry(reg, entry.entry_id):
        assert e.original_name, e.unique_id
        reg.async_update_entity(e.entity_id, disabled_by=None)
    await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    for e in er.async_entries_for_config_entry(reg, entry.entry_id):
        assert hass.states.get(e.entity_id).state not in ("unknown", "unavailable")
    print("ALL", len(er.async_entries_for_config_entry(reg, entry.entry_id)))
    assert not [r for r in caplog.records if r.levelname == "ERROR"]
    assert ksem.functions == {3}
    await hass.config_entries.async_unload(entry.entry_id)


async def test_equipment_added_later(hass, ksem):
    entry = await setup(hass, ksem)
    assert not entry.runtime_data.equipment
    add_equipment(ksem)
    entry.runtime_data._searched_at -= 10_000
    await refresh(hass, entry)
    assert len(entry.runtime_data.equipment) == 4
    assert state(hass, entry, "group_0_sub_power_import").state != "unavailable"
    await hass.config_entries.async_unload(entry.entry_id)


async def test_meter_only(hass, ksem):
    """A KSEM without identity, energy flow and per-phase counters."""
    for addr in list(ksem.regs):
        if addr >= 8192 or 592 <= addr < 800:
            del ksem.regs[addr]
    entry = await setup(hass, ksem)
    assert entry.state is ConfigEntryState.LOADED
    for e in er.async_entries_for_config_entry(er.async_get(hass), entry.entry_id):
        if not e.disabled_by:
            assert hass.states.get(e.entity_id).state != "unavailable"
    await hass.config_entries.async_unload(entry.entry_id)
