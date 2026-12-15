"""Config flow for the Airscape integration: add a fan, change its address.

Every other setting is on the Airscape page (the integration's Configure opens it).
"""

from __future__ import annotations

import logging
from typing import Any

import voluptuous as vol
from homeassistant.config_entries import ConfigFlow, ConfigFlowResult
from homeassistant.const import CONF_HOST
from homeassistant.core import HomeAssistant
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .api import AirscapeClient, AirscapeError
from .const import CONF_MINIMUM_SPEED, DEFAULT_MINIMUM_SPEED, DOMAIN

_LOGGER = logging.getLogger(__name__)


async def _probe(hass: HomeAssistant, host: str) -> dict[str, Any]:
    client = AirscapeClient(session=async_get_clientsession(hass), host=host)
    return await client.async_get_status()


class AirscapeConfigFlow(ConfigFlow, domain=DOMAIN):
    """Add a fan."""

    VERSION = 1

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        if user_input is not None:
            host = user_input[CONF_HOST].strip()
            try:
                data = await _probe(self.hass, host)
            except AirscapeError:
                errors["base"] = "cannot_connect"
            except Exception:  # noqa: BLE001
                _LOGGER.exception("Unexpected error adding the fan")
                errors["base"] = "unknown"
            else:
                await self.async_set_unique_id(dr.format_mac(data["macaddr"]))
                self._abort_if_unique_id_configured(updates={CONF_HOST: host})
                return self.async_create_entry(
                    title=f"AirScape {data['model']}",
                    data={CONF_HOST: host},
                    options={CONF_MINIMUM_SPEED: DEFAULT_MINIMUM_SPEED},
                )
        return self.async_show_form(
            step_id="user",
            data_schema=vol.Schema({vol.Required(CONF_HOST): str}),
            errors=errors,
        )

    async def async_step_reconfigure(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Change the fan's address."""
        entry = self._get_reconfigure_entry()
        errors: dict[str, str] = {}
        if user_input is not None:
            host = user_input[CONF_HOST].strip()
            try:
                data = await _probe(self.hass, host)
            except AirscapeError:
                errors["base"] = "cannot_connect"
            else:
                await self.async_set_unique_id(dr.format_mac(data["macaddr"]))
                if entry.unique_id is not None:
                    self._abort_if_unique_id_mismatch(reason="wrong_fan")
                return self.async_update_reload_and_abort(
                    entry, data_updates={CONF_HOST: host}
                )
        return self.async_show_form(
            step_id="reconfigure",
            data_schema=vol.Schema(
                {vol.Required(CONF_HOST, default=entry.data[CONF_HOST]): str}
            ),
            errors=errors,
        )
