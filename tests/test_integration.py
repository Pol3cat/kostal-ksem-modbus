from datetime import timedelta

from homeassistant.config_entries import ConfigEntryState
from homeassistant.helpers import config_validation as cv, entity_registry as er
from homeassistant.util import dt as dt_util
import voluptuous_serialize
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
    assert state(hass, entry, "flow_home_power").state == "unavailable"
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
