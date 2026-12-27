"""Setup dialog."""

from __future__ import annotations

from typing import Any

import voluptuous as vol

from homeassistant.config_entries import (
    ConfigFlow,
    ConfigFlowResult,
    OptionsFlowWithReload,
)
from homeassistant.const import CONF_HOST, CONF_PORT, CONF_SCAN_INTERVAL
from homeassistant.core import callback

from .const import (
    CONF_UNIT_ID,
    DEFAULT_PORT,
    DEFAULT_SCAN_INTERVAL,
    DEFAULT_UNIT_ID,
    DOMAIN,
    MAX_SCAN_INTERVAL,
    MIN_SCAN_INTERVAL,
)
from .coordinator import DeviceIdentity, KsemConfigEntry, read_identity
from .modbus import KsemConnectionError, KsemModbusError, ModbusTcpClient

SCHEMA = vol.Schema(
    {
        vol.Required(CONF_HOST): str,
        vol.Required(CONF_PORT, default=DEFAULT_PORT): vol.All(
            int, vol.Range(min=1, max=65535)
        ),
        vol.Required(CONF_UNIT_ID, default=DEFAULT_UNIT_ID): vol.All(
            int, vol.Range(min=0, max=255)
        ),
    }
)


async def _probe(data: dict[str, Any]) -> DeviceIdentity:
    client = ModbusTcpClient(data[CONF_HOST], data[CONF_PORT], data[CONF_UNIT_ID])
    try:
        return await read_identity(client)
    finally:
        await client.close()


class KsemConfigFlow(ConfigFlow, domain=DOMAIN):
    """Handle setup and changes of the connection."""

    VERSION = 1

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: KsemConfigEntry) -> KsemOptionsFlow:
        """Return the options dialog."""
        return KsemOptionsFlow()

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Ask for the connection and test it."""
        errors: dict[str, str] = {}
        if user_input is not None:
            user_input[CONF_HOST] = user_input[CONF_HOST].strip()
            self._async_abort_entries_match({CONF_HOST: user_input[CONF_HOST]})
            if identity := await self._try(user_input, errors):
                if identity.serial:
                    await self.async_set_unique_id(identity.serial)
                    self._abort_if_unique_id_configured()
                return self.async_create_entry(title="KSEM", data=user_input)
        return self.async_show_form(
            step_id="user",
            data_schema=self.add_suggested_values_to_schema(SCHEMA, user_input),
            errors=errors,
        )

    async def async_step_reconfigure(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Change the connection, for example after a new IP address."""
        entry = self._get_reconfigure_entry()
        errors: dict[str, str] = {}
        if user_input is not None:
            user_input[CONF_HOST] = user_input[CONF_HOST].strip()
            if identity := await self._try(user_input, errors):
                if identity.serial and entry.unique_id:
                    await self.async_set_unique_id(identity.serial)
                    self._abort_if_unique_id_mismatch()
                return self.async_update_reload_and_abort(entry, data=user_input)
        return self.async_show_form(
            step_id="reconfigure",
            data_schema=self.add_suggested_values_to_schema(
                SCHEMA, user_input or entry.data
            ),
            errors=errors,
        )

    async def _try(
        self, data: dict[str, Any], errors: dict[str, str]
    ) -> DeviceIdentity | None:
        try:
            return await _probe(data)
        except KsemConnectionError:
            errors["base"] = "cannot_connect"
        except KsemModbusError:
            errors["base"] = "modbus_error"
        return None


class KsemOptionsFlow(OptionsFlowWithReload):
    """Polling interval."""

    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Show the options."""
        if user_input is not None:
            return self.async_create_entry(data=user_input)
        return self.async_show_form(
            step_id="init",
            data_schema=vol.Schema(
                {
                    vol.Required(
                        CONF_SCAN_INTERVAL,
                        default=self.config_entry.options.get(
                            CONF_SCAN_INTERVAL, DEFAULT_SCAN_INTERVAL
                        ),
                    ): vol.All(
                        int, vol.Range(min=MIN_SCAN_INTERVAL, max=MAX_SCAN_INTERVAL)
                    )
                }
            ),
        )
