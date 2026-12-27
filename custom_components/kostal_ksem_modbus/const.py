"""Constants for the KOSTAL KSEM Modbus integration."""

DOMAIN = "kostal_ksem_modbus"
MANUFACTURER = "KOSTAL Solar Electric"

CONF_UNIT_ID = "unit_id"

DEFAULT_PORT = 502
DEFAULT_UNIT_ID = 1
DEFAULT_SCAN_INTERVAL = 5
MIN_SCAN_INTERVAL = 2
MAX_SCAN_INTERVAL = 300

# Energy counters change slowly, so they are read less often than power values.
ENERGY_INTERVAL = 30
# Register blocks the device rejected are tried again after this many seconds.
UNSUPPORTED_RETRY = 900
# Groups, sensors and wallboxes are searched again after this many seconds.
DISCOVERY_INTERVAL = 900
# Larger power values are treated as invalid (the KSEM measures up to 63 A directly).
MAX_PLAUSIBLE_POWER = 1_000_000
