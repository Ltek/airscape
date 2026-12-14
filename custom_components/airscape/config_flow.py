"""Config flow for the Airscape integration."""

from __future__ import annotations

import logging
from typing import Any

import voluptuous as vol
from homeassistant.config_entries import (
    ConfigEntry,
    ConfigFlow,
    ConfigFlowResult,
    OptionsFlow,
)
from homeassistant.const import CONF_HOST, UnitOfTime
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers import selector
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .api import AirscapeClient, AirscapeError
from .const import (
    CONF_MAX_SPEED,
    CONF_MINIMUM_SPEED,
    CONF_SCAN_INTERVAL,
    DEFAULT_MINIMUM_SPEED,
    DEFAULT_SCAN_INTERVAL,
    DOMAIN,
    MAX_SCAN_INTERVAL,
    MIN_SCAN_INTERVAL,
    RUN_MODES,
    SPEED_PRESETS,
)

_LOGGER = logging.getLogger(__name__)

IMPORT_RUN_MODE = "run_mode"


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

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> OptionsFlow:
        return AirscapeOptionsFlow()


class AirscapeOptionsFlow(OptionsFlow):
    """Settings, and copying values over from the old helpers."""

    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        return self.async_show_menu(step_id="init", menu_options=["settings", "import"])

    async def async_step_settings(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        options = self.config_entry.options
        if user_input is not None:
            return self.async_create_entry(
                data={**options, **{k: int(v) for k, v in user_input.items()}}
            )
        return self.async_show_form(
            step_id="settings",
            data_schema=vol.Schema(
                {
                    vol.Required(
                        CONF_MINIMUM_SPEED,
                        default=options.get(CONF_MINIMUM_SPEED, DEFAULT_MINIMUM_SPEED),
                    ): _box(1, 10),
                    vol.Required(
                        CONF_SCAN_INTERVAL,
                        default=options.get(CONF_SCAN_INTERVAL, DEFAULT_SCAN_INTERVAL),
                    ): _box(MIN_SCAN_INTERVAL, MAX_SCAN_INTERVAL, UnitOfTime.SECONDS),
                    vol.Required(
                        CONF_MAX_SPEED, default=options.get(CONF_MAX_SPEED, 0)
                    ): _box(0, 10),
                }
            ),
        )

    async def async_step_import(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Copy the current values of other entities (e.g. old helpers) into ours, once."""
        errors: dict[str, str] = {}
        if user_input is not None:
            targets = self._our_entities()
            for key, source in user_input.items():
                state = self.hass.states.get(source) if source else None
                target = targets.get(key)
                if state is None or target is None:
                    continue
                if key == IMPORT_RUN_MODE:
                    if state.state not in RUN_MODES:
                        errors[key] = "not_a_run_mode"
                        continue
                    await self.hass.services.async_call(
                        "select",
                        "select_option",
                        {"entity_id": target, "option": state.state},
                        blocking=True,
                    )
                else:
                    try:
                        value = float(state.state)
                    except ValueError:
                        errors[key] = "not_a_number"
                        continue
                    await self.hass.services.async_call(
                        "number",
                        "set_value",
                        {"entity_id": target, "value": value},
                        blocking=True,
                    )
            if not errors:
                return self.async_create_entry(data=dict(self.config_entry.options))

        fields: dict[Any, Any] = {
            vol.Optional(IMPORT_RUN_MODE): selector.EntitySelector(
                selector.EntitySelectorConfig(domain=["input_select", "select"])
            )
        }
        for key in SPEED_PRESETS:
            fields[vol.Optional(key)] = selector.EntitySelector(
                selector.EntitySelectorConfig(domain=["input_number", "number"])
            )
        return self.async_show_form(
            step_id="import", data_schema=vol.Schema(fields), errors=errors
        )

    def _our_entities(self) -> dict[str, str]:
        """Our run mode / preset entity IDs, by key."""
        registry = er.async_get(self.hass)
        found: dict[str, str] = {}
        for entry in er.async_entries_for_config_entry(registry, self.config_entry.entry_id):
            for wanted in (IMPORT_RUN_MODE, *SPEED_PRESETS):
                if entry.unique_id and entry.unique_id.endswith(f"_{wanted}"):
                    found[wanted] = entry.entity_id
        return found


def _box(low: int, high: int, unit: str | None = None) -> selector.NumberSelector:
    config = selector.NumberSelectorConfig(
        min=low, max=high, step=1, mode=selector.NumberSelectorMode.BOX
    )
    if unit:
        config["unit_of_measurement"] = unit
    return selector.NumberSelector(config)
