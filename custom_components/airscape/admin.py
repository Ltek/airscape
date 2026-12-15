"""The admin page: a panel (sidebar + the integration's Configure) and its websocket commands.

Every setting the options flow has is here too, on tabs, with live status. Admins only.
"""

from __future__ import annotations

import logging
from datetime import date as datetime_date
from datetime import time as dt_time
from pathlib import Path
from typing import Any

import voluptuous as vol
from homeassistant.components import websocket_api
from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import HomeAssistant, callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers import label_registry as lr
from homeassistant.helpers.script import async_validate_actions_config
from homeassistant.util import yaml as yaml_util

from .const import (
    ACTION_HOW,
    ACTION_PREFIX,
    ALARM_STATES,
    ALERTS,
    CLEARED_ALERTS,
    CLOSE_WHEN,
    CONF_ALARM_CODE,
    CONF_DEFAULT_EVERY,
    CONF_DEFAULT_MAX,
    CONF_DEFAULT_STOP,
    CONF_SIDEBAR,
    DEFAULTS,
    DISARM_METHODS,
    DOMAIN,
    EVENT_TYPES,
    MANUAL_START_OPTIONS,
    NOTIFY_MODES,
    OPEN_WHEN,
    PRESET_NAMES,
    REPEAT_STOP,
    RULES,
    RUN_MODES,
    SEASON_ACTIONS,
    SPEED_PRESETS,
    TEXT_DEFAULTS,
    VERSION,
    WAKE_WHEN,
    fallback_key,
)

_LOGGER = logging.getLogger(__name__)

PANEL_URL = "airscape"
PANEL_FILE = "airscape-panel.js"
STATIC_URL = f"/{DOMAIN}_static"
FRONTEND_DIR = Path(__file__).parent / "frontend"
KEEP_CODE = "__keep__"  # the page sends this to leave a stored alarm code as it is


# ----------------------------------------------------------------------------- validation
def _num(low: float, high: float, integer: bool = True):
    kind = vol.Coerce(int) if integer else vol.Coerce(float)
    return vol.All(kind, vol.Range(min=low, max=high))


def _opt_int(low: int, high: int):
    """A whole number, or empty (= the default)."""
    return vol.Any(None, vol.All("", lambda _: None), vol.All(vol.Coerce(int), vol.Range(min=low, max=high)))


def _opt_num(low: float, high: float):
    return vol.Any(None, "", vol.All(vol.Coerce(float), vol.Range(min=low, max=high)))


def _entity(domain: str | list[str] | None = None):
    def check(value: Any) -> Any:
        if value in (None, ""):
            return None
        value = cv.entity_id(value)
        if domain:
            domains = [domain] if isinstance(domain, str) else domain
            if value.split(".", 1)[0] not in domains:
                raise vol.Invalid(f"Expected {', '.join(domains)}")
        return value

    return check


def _entities(domain: str | list[str] | None = None):
    one = _entity(domain)
    return vol.All(
        vol.Any(None, [str]),
        lambda v: [e for e in (one(x) for x in (v or [])) if e],
    )


def _time(value: Any) -> str | None:
    if value in (None, ""):
        return None
    parsed: dt_time = cv.time(value)
    return parsed.strftime("%H:%M:%S")


def _notify_mode(can_repeat: bool):
    """off / once / repeat; true and false (settings from before 2026.12.15) are once and off."""
    modes = NOTIFY_MODES if can_repeat else ["off", "once"]

    def check(value: Any) -> str:
        if value is True:
            return "once"
        if value is False or value in (None, ""):
            return "off"
        if value not in modes:
            raise vol.Invalid(f"Expected one of {', '.join(modes)}")
        return value

    return check


def _monthday(value: Any) -> str:
    """MM-DD (e.g. 06-01)."""
    try:
        month, day = (int(x) for x in str(value).split("-")[:2])
        datetime_date(2024, month, day)  # a leap year: Feb 29 is allowed
    except (ValueError, TypeError) as err:
        raise vol.Invalid("Expected a date as MM-DD, e.g. 06-01") from err
    return f"{month:02d}-{day:02d}"


def _time_req(value: Any) -> str:
    result = _time(value)
    if result is None:
        raise vol.Invalid("Expected a time")
    return result


STEP = vol.Schema(
    {vol.Required("speed"): vol.In(PRESET_NAMES), vol.Required("after"): _num(0, 600)}
)


def _shades(default: int):
    item = vol.Schema(
        {
            vol.Required("entity"): _entity("cover"),
            vol.Optional("position", default=default): _num(0, 100),
        }
    )
    return vol.All(vol.Any(None, [item]), lambda v: [x for x in (v or []) if x["entity"]])


VALIDATORS: dict[str, Any] = {
    # fan
    "minimum_speed": _num(1, 10),
    "scan_interval": _num(5, 3600),
    "max_speed": _num(0, 10),
    "door_timeout": _num(10, 600),
    "failures_before_unavailable": _num(1, 20),
    CONF_SIDEBAR: cv.boolean,
    # watchdog, hibernate, seasons, hints
    "watchdog": cv.boolean,
    "watchdog_delay": _num(1, 1440),
    "hibernate_scan_interval": _num(5, 3600),
    "hibernate_stop_fan": cv.boolean,
    "hibernate_watchdog": cv.boolean,
    "seasons": vol.All(vol.Any(None, [vol.Schema({vol.Required("start"): _monthday, vol.Required("end"): _monthday})]),
                       lambda v: v or [], vol.Length(max=6)),
    "season_start_action": vol.In(SEASON_ACTIONS),
    "season_end_action": vol.In(SEASON_ACTIONS),
    "season_time": _time_req,
    "hint_enabled": cv.boolean,
    "hint_days": _num(1, 30),
    "hint_of": _num(1, 30),
    "hint_indoor_min": _num(-40, 120, integer=False),
    "hint_from": _time_req,
    "hint_to": _time_req,
    "idle_enabled": cv.boolean,
    "idle_days": _num(1, 365),
    # temperatures
    "indoor_sensors": _entities("sensor"),
    "indoor_rule": vol.In(RULES),
    "outdoor_sensors": _entities("sensor"),
    "outdoor_rule": vol.In(RULES),
    "cooling_margin": _num(0, 30, integer=False),
    "cooling_max_outdoor": _opt_num(-40, 120),
    # program
    "program_entity": _entity(),
    "program_state": vol.Any(None, cv.string),
    "program_delay": _num(0, 240),
    "program_if_already": cv.boolean,
    "multi_steps": vol.Any(None, [STEP]),
    "constant_only_if_off": cv.boolean,
    "wake_time": _time,
    "wake_when": vol.In(WAKE_WHEN),
    "wake_offset": _num(-180, 180),
    "wake_multi_steps": vol.Any(None, [STEP]),
    "wake_constant": vol.In(PRESET_NAMES),
    "wake_only_if_running": cv.boolean,
    "manual_start": vol.In(MANUAL_START_OPTIONS),
    # safety
    "windows_label": vol.Any(None, cv.string),
    "windows_entities": _entities(["binary_sensor", "cover"]),
    "windows_delay": _num(0, 600),
    "windows_run_mode_off": cv.boolean,
    "too_warm_margin": _num(-10, 30, integer=False),
    "too_warm_delay": _num(0, 120),
    "too_warm_run_mode_off": cv.boolean,
    "fan_stop_delay": _num(0, 3600),
    "fan_stop_run_mode_off": cv.boolean,
    "guard_windows": cv.boolean,
    "guard_alarm_entity": _entity("alarm_control_panel"),
    "guard_alarm_states": vol.All(vol.Any(None, [vol.In(ALARM_STATES)]), lambda v: v or []),
    # shades
    "open_shades": _shades(100),
    "open_when": vol.In(OPEN_WHEN),
    "close_shades": _shades(0),
    "close_when": vol.In(CLOSE_WHEN),
    "ask_timeout": _num(1, 120),
    # alarm
    "disarm_method": vol.In(DISARM_METHODS),
    "disarm_mode": vol.Any(None, cv.string),
    "disarm_skip_entity": _entity(),
    "alarm_panel": _entity("alarm_control_panel"),
    CONF_ALARM_CODE: vol.Any(None, cv.string),
    "disarm_script": _entity("script"),
    "bypass_run_mode": _entities(["input_boolean", "switch"]),
    "bypass_fan": _entities(["input_boolean", "switch"]),
    # notifications
    "notify_targets": vol.All(vol.Any(None, [cv.string]), lambda v: v or []),
    **{key: _notify_mode(rep) for key, rep in ALERTS.values()},
    CONF_DEFAULT_EVERY: _num(1, 1440),
    CONF_DEFAULT_MAX: _num(1, 100),
    CONF_DEFAULT_STOP: vol.In(REPEAT_STOP),
    **{f"notify_{a}_targets": vol.All(vol.Any(None, [cv.string]), lambda v: v or []) for a in ALERTS},
    **{f"notify_{a}_every": _opt_int(1, 1440) for a in ALERTS},
    **{f"notify_{a}_max": _opt_int(1, 100) for a in ALERTS},
    **{f"notify_{a}_stop": vol.In(["default", *REPEAT_STOP]) for a in ALERTS},
    **{f"notify_{a}_cleared": cv.boolean for a in CLEARED_ALERTS},
    "notify_ask_targets": vol.All(vol.Any(None, [cv.string]), lambda v: v or []),
    **{k: vol.Any(None, cv.string) for k in TEXT_DEFAULTS},
}
ACTION_KEYS = [f"{ACTION_PREFIX}{t}" for t in EVENT_TYPES]
for _t in EVENT_TYPES:
    VALIDATORS[f"{ACTION_PREFIX}{_t}_how"] = vol.In(ACTION_HOW)
    VALIDATORS[f"{ACTION_PREFIX}{_t}_script"] = _entity("script")
    VALIDATORS[f"{ACTION_PREFIX}{_t}_automation"] = _entity("automation")
    VALIDATORS[f"{ACTION_PREFIX}{_t}_skip_conditions"] = cv.boolean
# Changing these needs the fan's connection set up again (a reload).
CONNECTION_KEYS = ("scan_interval", "max_speed", "door_timeout", "failures_before_unavailable")


async def async_validate(
    hass: HomeAssistant, current: dict[str, Any], changes: dict[str, Any]
) -> tuple[dict[str, Any], dict[str, str]]:
    """Merge `changes` into `current`. Returns (options, {key: error})."""
    options = dict(current)
    errors: dict[str, str] = {}
    for key, value in changes.items():
        if key in ACTION_KEYS:
            try:
                options[key] = await _parse_actions(hass, value)
            except (vol.Invalid, HomeAssistantError, ValueError) as err:
                errors[key] = str(err)
            continue
        if key == CONF_ALARM_CODE and value == KEEP_CODE:
            continue
        validator = VALIDATORS.get(key)
        if validator is None:
            errors[key] = "Unknown setting"
            continue
        try:
            options[key] = validator(value)
        except (vol.Invalid, ValueError, TypeError) as err:
            errors[key] = str(err)
    for key in TEXT_DEFAULTS:  # an emptied text goes back to the default
        if key in changes and not options.get(key):
            options[key] = TEXT_DEFAULTS[key]
    return options, errors


async def _parse_actions(hass: HomeAssistant, value: Any) -> list[dict[str, Any]]:
    """Actions as YAML text (from the page) or a list; validated, then stored as given."""
    if value in (None, ""):
        return []
    if isinstance(value, str):
        if not value.strip():
            return []
        try:
            parsed = yaml_util.parse_yaml(value)
        except HomeAssistantError as err:
            raise ValueError(f"Not valid YAML: {err}") from err
    else:
        parsed = value
    if isinstance(parsed, dict):
        parsed = [parsed]
    if not isinstance(parsed, list):
        raise ValueError("Expected a list of actions")
    await async_validate_actions_config(hass, cv.SCRIPT_SCHEMA(parsed))
    return parsed


# ----------------------------------------------------------------------------- registration
async def async_setup_admin(hass: HomeAssistant) -> None:
    """Register the websocket commands, the files and the panel (once)."""
    data = hass.data.setdefault(f"{DOMAIN}_admin", {})
    if not data.get("commands"):
        for command in (ws_state, ws_save, ws_command, ws_export, ws_import_settings):
            websocket_api.async_register_command(hass, command)
        data["commands"] = True
    if not data.get("static"):
        try:
            from homeassistant.components.http import StaticPathConfig  # noqa: PLC0415

            await hass.http.async_register_static_paths(
                [StaticPathConfig(STATIC_URL, str(FRONTEND_DIR), False)]
            )
            data["static"] = True
        except Exception as err:  # noqa: BLE001 - no http (tests): the commands still work
            _LOGGER.debug("Airscape: page files not served: %s", err)
    await async_register_panel(hass)


async def async_register_panel(hass: HomeAssistant) -> None:
    """Register (again) the panel; in the sidebar when any fan's setting says so."""
    try:
        from homeassistant.components import frontend, panel_custom  # noqa: PLC0415
    except ImportError:
        return
    entries = hass.config_entries.async_entries(DOMAIN)
    sidebar = any(e.options.get(CONF_SIDEBAR, DEFAULTS[CONF_SIDEBAR]) for e in entries)
    try:
        bust = int((FRONTEND_DIR / PANEL_FILE).stat().st_mtime)
    except OSError:
        bust = 0
    try:
        if PANEL_URL in hass.data.get(frontend.DATA_PANELS, {}):
            frontend.async_remove_panel(hass, PANEL_URL, warn_if_unknown=False)
        await panel_custom.async_register_panel(
            hass,
            frontend_url_path=PANEL_URL,
            webcomponent_name="airscape-panel",
            sidebar_title="Airscape" if sidebar else None,
            sidebar_icon="mdi:fan" if sidebar else None,
            module_url=f"{STATIC_URL}/{PANEL_FILE}?v={VERSION}&m={bust}",
            require_admin=True,
            config_panel_domain=DOMAIN,
        )
    except Exception as err:  # noqa: BLE001 - no frontend (tests, safe mode)
        _LOGGER.debug("Airscape: admin page not registered: %s", err)


@callback
def async_remove_panel(hass: HomeAssistant) -> None:
    try:
        from homeassistant.components import frontend  # noqa: PLC0415

        frontend.async_remove_panel(hass, PANEL_URL, warn_if_unknown=False)
    except Exception:  # noqa: BLE001
        pass


def _label_windows(hass: HomeAssistant) -> dict[str, list[str]]:
    """For each label: its binary sensors and covers (what the window stop would watch)."""
    out: dict[str, list[str]] = {}
    for e in er.async_get(hass).entities.values():
        if e.domain in ("binary_sensor", "cover") and e.labels and not e.disabled_by:
            for label in e.labels:
                out.setdefault(label, []).append(e.entity_id)
    return {k: sorted(v) for k, v in out.items()}


# ----------------------------------------------------------------------------- commands
def _entry(hass: HomeAssistant, entry_id: str | None):
    entries = [
        e
        for e in hass.config_entries.async_entries(DOMAIN)
        if e.state is ConfigEntryState.LOADED
    ]
    if entry_id:
        entries = [e for e in entries if e.entry_id == entry_id]
    if not entries:
        raise HomeAssistantError("No Airscape fan is set up (or it isn't loaded)")
    return entries[0]


def _entities_of(hass: HomeAssistant, entry_id: str) -> dict[str, str]:
    """Our entity IDs by unique-ID key (fan, fanspd, run_mode, ...)."""
    out: dict[str, str] = {}
    for e in er.async_entries_for_config_entry(er.async_get(hass), entry_id):
        if e.unique_id and "_" in e.unique_id:
            out[e.unique_id.split("_", 1)[1]] = e.entity_id
    return out


@websocket_api.websocket_command(
    {vol.Required("type"): f"{DOMAIN}/admin/state", vol.Optional("entry_id"): str}
)
@websocket_api.require_admin
@callback
def ws_state(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict) -> None:
    """Everything the page shows for one fan."""
    try:
        entry = _entry(hass, msg.get("entry_id"))
    except HomeAssistantError as err:
        connection.send_result(msg["id"], {"version": VERSION, "error": str(err), "fans": []})
        return
    coordinator = entry.runtime_data
    engine = coordinator.engine
    options = _effective(entry)
    options[CONF_ALARM_CODE] = KEEP_CODE if entry.options.get(CONF_ALARM_CODE) else ""
    for key, can_repeat in ALERTS.values():
        options[key] = _notify_mode(can_repeat)(options.get(key))
    for key, default in (("open_shades", 100), ("close_shades", 0)):
        options[key] = [
            {"entity": v, "position": default} if isinstance(v, str) else v
            for v in (options.get(key) or [])
        ]
    for key in ACTION_KEYS:
        actions = entry.options.get(key) or []
        options[key] = yaml_util.dump(actions) if actions else ""
    data = coordinator.data or {}
    connection.send_result(
        msg["id"],
        {
            "version": VERSION,
            "entry_id": entry.entry_id,
            "fans": [
                {"entry_id": e.entry_id, "title": e.title}
                for e in hass.config_entries.async_entries(DOMAIN)
            ],
            "title": entry.title,
            "host": entry.data.get("host"),
            "options": options,
            "defaults": DEFAULTS,
            "fan": {
                "online": coordinator.last_update_success,
                "speed": int(data.get("fanspd") or 0),
                "max_speed": coordinator.client.max_speed,
                "timer": data.get("timeremaining"),
                "attic": data.get("attic"),
                "cfm": data.get("cfm"),
                "power": data.get("power"),
                "model": data.get("model"),
                "softver": data.get("softver"),
                "doors_moving": bool(data.get("doorinprocess")),
            },
            "engine": engine.snapshot() if engine else None,
            "entities": _entities_of(hass, entry.entry_id),
            "labels": sorted(
                ({"id": lbl.label_id, "name": lbl.name} for lbl in lr.async_get(hass).async_list_labels()),
                key=lambda x: x["name"].lower(),
            ),
            "choices": {
                "rules": RULES,
                "presets": PRESET_NAMES,
                "manual_start": MANUAL_START_OPTIONS,
                "open_when": OPEN_WHEN,
                "close_when": CLOSE_WHEN,
                "disarm_methods": DISARM_METHODS,
                "alarm_states": ALARM_STATES,
                "run_modes": RUN_MODES,
                "events": EVENT_TYPES,
                "wake_when": WAKE_WHEN,
                "notify_modes": NOTIFY_MODES,
                "alerts": {a: {"key": k, "repeat": r, "cleared": a in CLEARED_ALERTS} for a, (k, r) in ALERTS.items()},
                "repeat_stop": REPEAT_STOP,
                "season_actions": SEASON_ACTIONS,
                "label_windows": _label_windows(hass),
                "action_how": ACTION_HOW,
                "speed_presets": list(SPEED_PRESETS),
            },
        },
    )


@websocket_api.websocket_command(
    {
        vol.Required("type"): f"{DOMAIN}/admin/save",
        vol.Required("entry_id"): str,
        vol.Required("options"): dict,
    }
)
@websocket_api.require_admin
@websocket_api.async_response
async def ws_save(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict) -> None:
    """Save changed settings. Nothing is saved when any of them is not valid."""
    try:
        entry = _entry(hass, msg["entry_id"])
    except HomeAssistantError as err:
        connection.send_error(msg["id"], "not_found", str(err))
        return
    options, errors = await async_validate(hass, dict(entry.options), msg["options"])
    if errors:
        connection.send_result(msg["id"], {"saved": False, "errors": errors})
        return
    hass.config_entries.async_update_entry(entry, options=options)
    connection.send_result(msg["id"], {"saved": True, "errors": {}})


@websocket_api.websocket_command(
    {
        vol.Required("type"): f"{DOMAIN}/admin/command",
        vol.Required("entry_id"): str,
        vol.Required("command"): vol.In(
            ["run_mode", "speed", "preset", "safety", "open_shades", "close_shades", "add_time", "hibernate"]
        ),
        vol.Optional("key"): str,
        vol.Optional("value"): vol.Any(str, int, float, bool),
    }
)
@websocket_api.require_admin
@websocket_api.async_response
async def ws_command(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict) -> None:
    """The Overview tab's controls."""
    try:
        entry = _entry(hass, msg["entry_id"])
        engine = entry.runtime_data.engine
        command, value = msg["command"], msg.get("value")
        if command == "run_mode":
            await engine.async_set_run_mode(str(value), "Set on the Airscape page")
        elif command == "speed":
            await engine.async_set_speed(int(value), "Speed set on the Airscape page")
        elif command == "preset":
            key = msg.get("key", "")
            if key not in SPEED_PRESETS:
                raise HomeAssistantError(f"Unknown preset {key}")
            engine.set_preset(key, float(int(value)))
        elif command == "safety":
            engine.set_safety(msg.get("key", ""), bool(value))
        elif command == "hibernate":
            await engine.async_set_hibernate(bool(value), "Set on the Airscape page")
        elif command == "open_shades":
            await engine.async_open_shades()
        elif command == "close_shades":
            await engine.async_close_shades()
        elif command == "add_time":
            if not (entry.runtime_data.data or {}).get("fanspd"):
                raise HomeAssistantError("The fan is off: start it before adding time")
            await entry.runtime_data.async_run(entry.runtime_data.client.async_add_hour)
    except HomeAssistantError as err:
        connection.send_error(msg["id"], "failed", str(err))
        return
    connection.send_result(msg["id"], {"ok": True})


# ----------------------------------------------------------------------------- export / import
EXPORT_KEY = "airscape_settings"
EXPORT_VERSION = 1
PRESET_SCHEMA = vol.Schema({vol.In(list(SPEED_PRESETS)): _num(1, 10)})


def _effective(entry) -> dict[str, Any]:
    """The entry's options with every default filled in (what the engine uses)."""
    out = {}
    for k, v in DEFAULTS.items():
        old = fallback_key(k)
        if old and k not in entry.options and old in entry.options:
            k_from = old
        else:
            k_from = k
        out[k] = entry.options.get(k_from, v)
    out.setdefault(CONF_SIDEBAR, entry.options.get(CONF_SIDEBAR, DEFAULTS[CONF_SIDEBAR]))
    return out


@websocket_api.websocket_command(
    {vol.Required("type"): f"{DOMAIN}/admin/export", vol.Required("entry_id"): str}
)
@websocket_api.require_admin
@callback
def ws_export(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict) -> None:
    """Every setting and the speed presets as YAML. The alarm code is left out."""
    try:
        entry = _entry(hass, msg["entry_id"])
    except HomeAssistantError as err:
        connection.send_error(msg["id"], "not_found", str(err))
        return
    options = _effective(entry)
    options.pop(CONF_ALARM_CODE, None)
    engine = entry.runtime_data.engine
    data = {
        EXPORT_KEY: EXPORT_VERSION,
        "integration_version": VERSION,
        "fan": entry.title,
        "options": options,
        "presets": {k: int(v) for k, v in engine.presets.items()},
    }
    text = (
        "# Airscape (Ltek) settings. Import on the Airscape page: Settings → Export and import.\n"
        "# The alarm code is not included.\n" + yaml_util.dump(data)
    )
    connection.send_result(msg["id"], {"text": text, "filename": "airscape-settings.yaml"})


def _parse_import(text: str) -> tuple[dict[str, Any], dict[str, Any]]:
    """(options, presets) from an exported file, or from a plain mapping of settings."""
    try:
        data = yaml_util.parse_yaml(text)
    except HomeAssistantError as err:
        raise ValueError(f"Not a valid YAML or JSON file: {err}") from err
    if not isinstance(data, dict):
        raise ValueError("Expected the settings as a mapping (key: value)")
    if EXPORT_KEY in data or "options" in data:
        options, presets = data.get("options") or {}, data.get("presets") or {}
    else:
        options, presets = data, data.pop("presets", None) or {}
    if not isinstance(options, dict) or not isinstance(presets, dict):
        raise ValueError("options and presets must be mappings")
    return dict(options), dict(presets)


def _short(value: Any) -> str:
    text = value if isinstance(value, str) else yaml_util.dump(value).strip() if value not in (None, [], {}) else ""
    text = " ".join(str(text).split())
    return text if len(text) <= 160 else text[:157] + "…"


@websocket_api.websocket_command(
    {
        vol.Required("type"): f"{DOMAIN}/admin/import_settings",
        vol.Required("entry_id"): str,
        vol.Required("text"): str,
        vol.Optional("apply", default=False): bool,
    }
)
@websocket_api.require_admin
@websocket_api.async_response
async def ws_import_settings(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict
) -> None:
    """Check a settings file and list what it changes; with apply, save it (all or nothing).

    Settings not in the file stay as they are. Unknown settings are skipped and listed.
    """
    try:
        entry = _entry(hass, msg["entry_id"])
    except HomeAssistantError as err:
        connection.send_error(msg["id"], "not_found", str(err))
        return
    try:
        incoming, presets = _parse_import(msg["text"])
    except ValueError as err:
        connection.send_result(msg["id"], {"applied": False, "error": str(err), "changes": [],
                                           "errors": {}, "skipped": []})
        return
    known = set(VALIDATORS) | set(ACTION_KEYS)
    skipped = sorted(k for k in incoming if k not in known)
    incoming = {k: v for k, v in incoming.items() if k in known}
    options, errors = await async_validate(hass, dict(entry.options), incoming)
    try:
        presets = PRESET_SCHEMA(presets)
    except vol.Invalid as err:
        errors["presets"] = str(err)
        presets = {}
    before = _effective(entry)
    changes = []
    for key in sorted(incoming):
        if key in errors:
            continue
        old, new = before.get(key), options.get(key)
        if key == CONF_ALARM_CODE:
            if new != entry.options.get(CONF_ALARM_CODE):
                changes.append({"key": key, "before": "(hidden)", "after": "(new code)"})
            continue
        if old != new:
            changes.append({"key": key, "before": _short(old), "after": _short(new)})
    engine = entry.runtime_data.engine
    for key, value in sorted(presets.items()):
        if int(engine.presets.get(key, 0)) != value:
            changes.append({"key": key, "before": str(int(engine.presets.get(key, 0))), "after": str(value)})
    applied = False
    if msg["apply"] and not errors:
        for key, value in presets.items():
            engine.set_preset(key, float(value))
        if options != dict(entry.options):
            hass.config_entries.async_update_entry(entry, options=options)
        engine.record("settings", f"Imported settings: {len(changes)} change(s)")
        applied = True
    connection.send_result(
        msg["id"],
        {"applied": applied, "changes": changes, "errors": errors, "skipped": skipped, "error": None},
    )
