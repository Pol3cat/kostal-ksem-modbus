# KOSTAL Smart Energy Meter (Modbus) for Home Assistant

🇩🇪 [Deutsche Version](README.md)

Reads the KOSTAL Smart Energy Meter (KSEM) locally via Modbus TCP, without cloud or YAML. The integration only reads and never writes to the device.

It detects what your KSEM provides and only creates entities for that: from a plain meter to a system with inverters, battery, wallboxes and additional current sensors.

> **Status:** Meter, inverter and battery values have been checked on a real KSEM G2. **Wallboxes, groups and additional current sensors** follow the KOSTAL specification but have only been tested in a simulation. Please report your experience as an [issue](https://github.com/Pol3cat/kostal-ksem-modbus/issues).

## Requirements

- Home Assistant 2026.1 or newer
- **TCP Slave** enabled in the Modbus settings of the KSEM (port 502)

Built for the KSEM G2. The underlying KOSTAL specification also covers the G1.

## Installation

**Marketplace (Home Assistant 2026.11 and newer):** open **Settings > Marketplace**, select **Add from link**, enter `Pol3cat/kostal-ksem-modbus`, install it and restart Home Assistant.

**HACS (2026.10 and older):** add `https://github.com/Pol3cat/kostal-ksem-modbus` as a custom repository of type **Integration**, download it and restart.

**Manually:** copy `custom_components/kostal_ksem_modbus` to `/config/custom_components/` and restart.

Then add "KOSTAL Smart Energy Meter" under **Settings > Devices & services** and enter the IP address. Port 502 and unit ID 1 are the defaults. The polling interval can be changed in the options (2 to 300 seconds, default 5).

## Values

| Area | Enabled | Can be enabled |
|---|---|---|
| Grid | Power, import, export, frequency, power factor | Reactive and apparent power |
| Meter | Imported and exported energy | Energy per phase, reactive and apparent energy |
| Per phase | Power, voltage, current | Import, export, reactive and apparent power, power factor |
| Energy flow | Home consumption (total, from PV, battery and grid), PV power DC, inverter AC, battery power and state of charge | Grid power of the energy manager, inverter control value, curtailment status (unclear) |
| Wallboxes combined | – | Charging power (total, from PV, battery and grid), charge mode |
| Each wallbox | Status, charging power, session energy and duration, current per phase | Maximum current, current limits, error code |
| Each group and current sensor | Power, energy, current, voltage (sensors only) | Apparent power and energy, power factor, type |

Wallboxes, groups and sensors appear as separate devices once they are configured in the KSEM. The integration searches for changes every 15 minutes.

**Signs:** grid power is positive when importing and negative when exporting. Battery power is positive when discharging and negative when charging.

**Curtailment status (unclear):** KOSTAL does not document the values. On the test device it was permanently on although no limit was active, so do not use it in automations.

**Energy dashboard:** if another meter for the same grid connection is already configured there, use only one of them, otherwise energy is counted twice.

## Troubleshooting

- **Cannot connect:** check the IP address and enable **TCP Slave**. Modbus over TLS (port 802) is not supported.
- **Values are missing:** your KSEM does not provide that register range. The integration retries every 15 minutes.
- **Polling is slow:** increase the interval if you have many groups and sensors.

Please attach the diagnostics download to issues. It contains no IP address or serial numbers, but it does contain measured values.

## License

[MIT](LICENSE). This is a private project and not an official KOSTAL product.
