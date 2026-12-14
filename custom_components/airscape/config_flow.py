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
    ACTION_PREFIX,
    ALARM_STATES,
    CLOSE_WHEN,
    CONF_ALARM_CODE,
    CONF_ALARM_PANEL,
    CONF_ASK_TIMEOUT,
    CONF_BYPASS_FAN,
    CONF_BYPASS_RUN_MODE,
    CONF_CLOSE_SHADES,
    CONF_CLOSE_WHEN,
    CONF_CONSTANT_ONLY_IF_OFF,
    CONF_COOLING_MARGIN,
    CONF_COOLING_MAX_OUTDOOR,
    CONF_DISARM_METHOD,
    CONF_DISARM_MODE,
    CONF_DISARM_SCRIPT,
    CONF_DISARM_SKIP_ENTITY,
    CONF_DOOR_TIMEOUT,
    CONF_FAILURES,
    CONF_FAN_STOP_DELAY,
    CONF_FAN_STOP_RUN_MODE_OFF,
    CONF_GUARD_ALARM_ENTITY,
    CONF_GUARD_ALARM_STATES,
    CONF_GUARD_WINDOWS,
    CONF_INDOOR_RULE,
    CONF_INDOOR_SENSORS,
    CONF_MANUAL_START,
    CONF_MAX_SPEED,
    CONF_MINIMUM_SPEED,
    CONF_MULTI_STEPS,
    CONF_NOTIFY_BLOCKED,
    CONF_NOTIFY_BYPASS,
    CONF_NOTIFY_BYPASS_FAN,
    CONF_NOTIFY_SAFETY,
    CONF_NOTIFY_TARGETS,
    CONF_OPEN_SHADES,
    CONF_OPEN_WHEN,
    CONF_OUTDOOR_RULE,
    CONF_OUTDOOR_SENSORS,
    CONF_PROGRAM_DELAY,
    CONF_PROGRAM_ENTITY,
    CONF_PROGRAM_IF_ALREADY,
    CONF_PROGRAM_STATE,
    CONF_SCAN_INTERVAL,
    CONF_TOO_WARM_DELAY,
    CONF_TOO_WARM_MARGIN,
    CONF_TOO_WARM_RUN_MODE_OFF,
    CONF_WAKE_CONSTANT,
    CONF_WAKE_MULTI_STEPS,
    CONF_WAKE_OFFSET,
    CONF_WAKE_ONLY_IF_RUNNING,
    CONF_WAKE_TIME,
    CONF_WAKE_WHEN,
    CONF_WINDOWS_DELAY,
    CONF_WINDOWS_ENTITIES,
    CONF_WINDOWS_LABEL,
    CONF_WINDOWS_RUN_MODE_OFF,
    DEFAULT_MINIMUM_SPEED,
    DEFAULTS,
    DISARM_METHODS,
    DOMAIN,
    EVENT_TYPES,
    MANUAL_START_OPTIONS,
    MAX_SCAN_INTERVAL,
    MIN_SCAN_INTERVAL,
    OPEN_WHEN,
    PRESET_NAMES,
    RULES,
    RUN_MODES,
    SPEED_PRESETS,
    TEXT_DEFAULTS,
    WAKE_WHEN,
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
    """Settings, the engine's options, and copying values over from the old helpers."""

    def _get(self, key: str) -> Any:
        value = self.config_entry.options.get(key, DEFAULTS.get(key))
        if value is None:
            return DEFAULTS.get(key)
        if key in (CONF_OPEN_SHADES, CONF_CLOSE_SHADES):
            # Older lists may hold plain entity IDs: show them as {entity, position}.
            default = 100 if key == CONF_OPEN_SHADES else 0
            value = [
                {"entity": v, "position": default} if isinstance(v, str) else v for v in value
            ]
        return value

    def _save(self, user_input: dict[str, Any], keys: list[str]) -> ConfigFlowResult:
        """Store a page. A field left empty is stored as cleared."""
        options = dict(self.config_entry.options)
        for key in keys:
            value = user_input.get(key)
            if value in (None, ""):
                default = DEFAULTS.get(key)
                value = [] if isinstance(default, list) else (
                    "" if isinstance(default, str) else None
                )
            options[key] = value
        return self.async_create_entry(data=options)

    def _form(self, step_id: str, fields: dict[Any, Any]) -> ConfigFlowResult:
        return self.async_show_form(step_id=step_id, data_schema=vol.Schema(fields))

    def _opt(self, key: str) -> vol.Optional:
        """An optional field that shows the current value and can be cleared."""
        value = self._get(key)
        if value in (None, "", []):
            return vol.Optional(key)
        return vol.Optional(key, description={"suggested_value": value})

    def _req(self, key: str) -> vol.Required:
        return vol.Required(key, default=self._get(key))

    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        return self.async_show_menu(
            step_id="init",
            menu_options=[
                "settings",
                "temperatures",
                "program",
                "safety",
                "shades",
                "alarm",
                "notifications",
                "actions",
                "import",
            ],
        )

    async def async_step_settings(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        keys = [CONF_MINIMUM_SPEED, CONF_SCAN_INTERVAL, CONF_MAX_SPEED, CONF_DOOR_TIMEOUT, CONF_FAILURES]
        if user_input is not None:
            return self._save({k: int(v) for k, v in user_input.items()}, keys)
        return self._form(
            "settings",
            {
                self._req(CONF_MINIMUM_SPEED): _box(1, 10),
                self._req(CONF_SCAN_INTERVAL): _box(
                    MIN_SCAN_INTERVAL, MAX_SCAN_INTERVAL, UnitOfTime.SECONDS
                ),
                self._req(CONF_MAX_SPEED): _box(0, 10),
                self._req(CONF_DOOR_TIMEOUT): _box(10, 600, UnitOfTime.SECONDS),
                self._req(CONF_FAILURES): _box(1, 20),
            },
        )

    async def async_step_temperatures(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        keys = [
            CONF_INDOOR_SENSORS,
            CONF_INDOOR_RULE,
            CONF_OUTDOOR_SENSORS,
            CONF_OUTDOOR_RULE,
            CONF_COOLING_MARGIN,
            CONF_COOLING_MAX_OUTDOOR,
        ]
        if user_input is not None:
            return self._save(user_input, keys)
        temp = selector.EntitySelector(
            selector.EntitySelectorConfig(
                domain="sensor", device_class="temperature", multiple=True
            )
        )
        unit = self.hass.config.units.temperature_unit
        return self._form(
            "temperatures",
            {
                self._opt(CONF_INDOOR_SENSORS): temp,
                self._req(CONF_INDOOR_RULE): _choice(RULES, "rule"),
                self._opt(CONF_OUTDOOR_SENSORS): temp,
                self._req(CONF_OUTDOOR_RULE): _choice(RULES, "rule"),
                self._req(CONF_COOLING_MARGIN): _box(0, 30, unit, step=0.5),
                self._opt(CONF_COOLING_MAX_OUTDOOR): _box(-40, 120, unit, step=0.5),
            },
        )

    async def async_step_program(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        keys = [
            CONF_PROGRAM_ENTITY,
            CONF_PROGRAM_STATE,
            CONF_PROGRAM_DELAY,
            CONF_PROGRAM_IF_ALREADY,
            CONF_MULTI_STEPS,
            CONF_CONSTANT_ONLY_IF_OFF,
            CONF_WAKE_WHEN,
            CONF_WAKE_TIME,
            CONF_WAKE_OFFSET,
            CONF_WAKE_MULTI_STEPS,
    CONF_WAKE_ONLY_IF_RUNNING,
            CONF_WAKE_CONSTANT,
            CONF_WAKE_ONLY_IF_RUNNING,
            CONF_MANUAL_START,
        ]
        if user_input is not None:
            return self._save(user_input, keys)
        return self._form(
            "program",
            {
                self._opt(CONF_PROGRAM_ENTITY): selector.EntitySelector(),
                self._opt(CONF_PROGRAM_STATE): selector.TextSelector(),
                self._req(CONF_PROGRAM_DELAY): _box(0, 240, UnitOfTime.MINUTES),
                self._req(CONF_PROGRAM_IF_ALREADY): selector.BooleanSelector(),
                self._opt(CONF_MULTI_STEPS): _steps(),
                self._req(CONF_CONSTANT_ONLY_IF_OFF): selector.BooleanSelector(),
                self._req(CONF_WAKE_WHEN): _choice(WAKE_WHEN, "wake_when"),
                self._opt(CONF_WAKE_TIME): selector.TimeSelector(),
                self._req(CONF_WAKE_OFFSET): _box(-180, 180, UnitOfTime.MINUTES),
                self._opt(CONF_WAKE_MULTI_STEPS): _steps(),
                self._req(CONF_WAKE_CONSTANT): _choice(PRESET_NAMES, "preset"),
                self._req(CONF_WAKE_ONLY_IF_RUNNING): selector.BooleanSelector(),
                self._req(CONF_MANUAL_START): _choice(MANUAL_START_OPTIONS, "manual_start"),
            },
        )

    async def async_step_safety(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        keys = [
            CONF_WINDOWS_LABEL,
            CONF_WINDOWS_ENTITIES,
            CONF_WINDOWS_DELAY,
            CONF_WINDOWS_RUN_MODE_OFF,
            CONF_TOO_WARM_MARGIN,
            CONF_TOO_WARM_DELAY,
            CONF_TOO_WARM_RUN_MODE_OFF,
            CONF_FAN_STOP_DELAY,
            CONF_FAN_STOP_RUN_MODE_OFF,
            CONF_GUARD_WINDOWS,
            CONF_GUARD_ALARM_ENTITY,
            CONF_GUARD_ALARM_STATES,
        ]
        if user_input is not None:
            return self._save(user_input, keys)
        unit = self.hass.config.units.temperature_unit
        return self._form(
            "safety",
            {
                self._opt(CONF_WINDOWS_LABEL): selector.LabelSelector(),
                self._opt(CONF_WINDOWS_ENTITIES): selector.EntitySelector(
                    selector.EntitySelectorConfig(
                        domain=["binary_sensor", "cover"], multiple=True
                    )
                ),
                self._req(CONF_WINDOWS_DELAY): _box(0, 600, UnitOfTime.SECONDS),
                self._req(CONF_WINDOWS_RUN_MODE_OFF): selector.BooleanSelector(),
                self._req(CONF_TOO_WARM_MARGIN): _box(-10, 30, unit, step=0.5),
                self._req(CONF_TOO_WARM_DELAY): _box(0, 120, UnitOfTime.MINUTES),
                self._req(CONF_TOO_WARM_RUN_MODE_OFF): selector.BooleanSelector(),
                self._req(CONF_FAN_STOP_DELAY): _box(0, 3600, UnitOfTime.SECONDS),
                self._req(CONF_FAN_STOP_RUN_MODE_OFF): selector.BooleanSelector(),
                self._req(CONF_GUARD_WINDOWS): selector.BooleanSelector(),
                self._opt(CONF_GUARD_ALARM_ENTITY): selector.EntitySelector(
                    selector.EntitySelectorConfig(domain="alarm_control_panel")
                ),
                self._req(CONF_GUARD_ALARM_STATES): selector.SelectSelector(
                    selector.SelectSelectorConfig(
                        options=ALARM_STATES, multiple=True, translation_key="alarm_state"
                    )
                ),
            },
        )

    async def async_step_shades(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        keys = [CONF_OPEN_SHADES, CONF_OPEN_WHEN, CONF_CLOSE_SHADES, CONF_CLOSE_WHEN, CONF_ASK_TIMEOUT]
        if user_input is not None:
            return self._save(user_input, keys)
        return self._form(
            "shades",
            {
                self._opt(CONF_OPEN_SHADES): _shades(100),
                self._req(CONF_OPEN_WHEN): _choice(OPEN_WHEN, "open_when"),
                self._opt(CONF_CLOSE_SHADES): _shades(0),
                self._req(CONF_CLOSE_WHEN): _choice(CLOSE_WHEN, "close_when"),
                self._req(CONF_ASK_TIMEOUT): _box(1, 120, UnitOfTime.MINUTES),
            },
        )

    async def async_step_alarm(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        keys = [
            CONF_DISARM_METHOD,
            CONF_DISARM_MODE,
            CONF_DISARM_SKIP_ENTITY,
    CONF_DOOR_TIMEOUT,
    CONF_FAILURES,
            CONF_ALARM_PANEL,
            CONF_ALARM_CODE,
            CONF_DISARM_SCRIPT,
            CONF_BYPASS_RUN_MODE,
            CONF_BYPASS_FAN,
        ]
        if user_input is not None:
            return self._save(user_input, keys)
        toggles = selector.EntitySelector(
            selector.EntitySelectorConfig(domain=["input_boolean", "switch"], multiple=True)
        )
        return self._form(
            "alarm",
            {
                self._req(CONF_DISARM_METHOD): _choice(DISARM_METHODS, "disarm_method"),
                self._opt(CONF_DISARM_MODE): selector.TextSelector(),
                self._opt(CONF_DISARM_SKIP_ENTITY): selector.EntitySelector(),
                self._opt(CONF_ALARM_PANEL): selector.EntitySelector(
                    selector.EntitySelectorConfig(domain="alarm_control_panel")
                ),
                self._opt(CONF_ALARM_CODE): selector.TextSelector(
                    selector.TextSelectorConfig(type=selector.TextSelectorType.PASSWORD)
                ),
                self._opt(CONF_DISARM_SCRIPT): selector.EntitySelector(
                    selector.EntitySelectorConfig(domain="script")
                ),
                self._opt(CONF_BYPASS_RUN_MODE): toggles,
                self._opt(CONF_BYPASS_FAN): toggles,
            },
        )

    async def async_step_notifications(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        keys = [
            CONF_NOTIFY_TARGETS,
            CONF_NOTIFY_SAFETY,
            CONF_NOTIFY_BYPASS,
            CONF_NOTIFY_BYPASS_FAN,
            CONF_NOTIFY_BLOCKED,
            *TEXT_DEFAULTS,
        ]
        if user_input is not None:
            return self._save(user_input, keys)
        services = sorted(
            f"notify.{name}" for name in self.hass.services.async_services_for_domain("notify")
        )
        return self._form(
            "notifications",
            {
                self._opt(CONF_NOTIFY_TARGETS): selector.SelectSelector(
                    selector.SelectSelectorConfig(
                        options=services, multiple=True, custom_value=True
                    )
                ),
                self._req(CONF_NOTIFY_SAFETY): selector.BooleanSelector(),
                self._req(CONF_NOTIFY_BYPASS): selector.BooleanSelector(),
                self._req(CONF_NOTIFY_BYPASS_FAN): selector.BooleanSelector(),
                self._req(CONF_NOTIFY_BLOCKED): selector.BooleanSelector(),
                **{self._req(key): selector.TextSelector() for key in TEXT_DEFAULTS},
            },
        )

    async def async_step_actions(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        keys = [f"{ACTION_PREFIX}{t}" for t in EVENT_TYPES]
        if user_input is not None:
            return self._save(user_input, keys)
        return self._form(
            "actions", {self._opt(key): selector.ActionSelector() for key in keys}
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


def _box(
    low: float, high: float, unit: str | None = None, step: float = 1
) -> selector.NumberSelector:
    config = selector.NumberSelectorConfig(
        min=low, max=high, step=step, mode=selector.NumberSelectorMode.BOX
    )
    if unit:
        config["unit_of_measurement"] = unit
    return selector.NumberSelector(config)


def _choice(options: list[str], translation_key: str) -> selector.SelectSelector:
    return selector.SelectSelector(
        selector.SelectSelectorConfig(
            options=options,
            mode=selector.SelectSelectorMode.DROPDOWN,
            translation_key=translation_key,
        )
    )


def _shades(default_position: int) -> selector.ObjectSelector:
    """A list of shades, each with the position to move it to (0 = closed, 100 = open)."""
    return selector.ObjectSelector(
        selector.ObjectSelectorConfig(
            multiple=True,
            label_field="entity",
            fields={
                "entity": {"required": True, "selector": {"entity": {"domain": "cover"}}},
                "position": {
                    "required": True,
                    "default": default_position,
                    "selector": {
                        "number": {
                            "min": 0,
                            "max": 100,
                            "step": 1,
                            "unit_of_measurement": "%",
                            "mode": "slider",
                        }
                    },
                },
            },
        )
    )


def _steps() -> selector.ObjectSelector:
    """Program steps: a preset, and minutes after the previous step."""
    return selector.ObjectSelector(
        selector.ObjectSelectorConfig(
            multiple=True,
            label_field="speed",
            fields={
                "speed": {
                    "required": True,
                    "selector": {
                        "select": {"options": PRESET_NAMES, "translation_key": "preset"}
                    },
                },
                "after": {
                    "required": True,
                    "selector": {"number": {"min": 0, "max": 600, "unit_of_measurement": "min"}},
                },
            },
        )
    )
