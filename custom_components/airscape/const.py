"""Constants for the Airscape (Ltek) integration."""

from __future__ import annotations

from typing import Any

DOMAIN = "airscape"
VERSION = "2026.12.15.9"

EVENT = "airscape_event"

# --- Settings -------------------------------------------------------------------------------
CONF_MINIMUM_SPEED = "minimum_speed"
CONF_SCAN_INTERVAL = "scan_interval"
CONF_MAX_SPEED = "max_speed"  # 0 = from the model
CONF_DOOR_TIMEOUT = "door_timeout"  # seconds
CONF_FAILURES = "failures_before_unavailable"
CONF_SIDEBAR = "sidebar"

DEFAULT_MINIMUM_SPEED = 1
DEFAULT_SCAN_INTERVAL = 5
MIN_SCAN_INTERVAL = 5
MAX_SCAN_INTERVAL = 3600

# --- Run modes ------------------------------------------------------------------------------
# The state is the label itself, so automations and templates that compared the old
# input_select's state keep working unchanged.
RUN_MODE_OFF = "Off"
RUN_MODE_MULTI = "Multi Speed"
RUN_MODE_CONSTANT = "Constant"
RUN_MODE_NO_FAN = "No Fan"
RUN_MODES = [RUN_MODE_OFF, RUN_MODE_MULTI, RUN_MODE_CONSTANT, RUN_MODE_NO_FAN]

# Speed presets: key -> default. Program steps name them by their short name.
SPEED_PRESETS: dict[str, int] = {
    "low_speed": 2,
    "medium_speed": 5,
    "high_speed": 8,
    "constant_speed": 5,
}
PRESET_NAMES = ["low", "medium", "high", "constant"]

# --- Temperatures ---------------------------------------------------------------------------
CONF_INDOOR_SENSORS = "indoor_sensors"
CONF_INDOOR_RULE = "indoor_rule"
CONF_OUTDOOR_SENSORS = "outdoor_sensors"
CONF_OUTDOOR_RULE = "outdoor_rule"
CONF_COOLING_MARGIN = "cooling_margin"
CONF_COOLING_MAX_OUTDOOR = "cooling_max_outdoor"
RULES = ["average", "highest", "lowest", "median", "first"]

# --- Program --------------------------------------------------------------------------------
CONF_PROGRAM_ENTITY = "program_entity"
CONF_PROGRAM_STATE = "program_state"
CONF_PROGRAM_DELAY = "program_delay"  # minutes
CONF_PROGRAM_IF_ALREADY = "program_if_already"
CONF_MULTI_STEPS = "multi_steps"
CONF_CONSTANT_ONLY_IF_OFF = "constant_only_if_off"
CONF_WAKE_TIME = "wake_time"
CONF_WAKE_WHEN = "wake_when"
CONF_WAKE_OFFSET = "wake_offset"  # minutes; negative = before
WAKE_WHEN = ["time", "dawn", "sunrise"]
CONF_WAKE_MULTI_STEPS = "wake_multi_steps"
CONF_WAKE_CONSTANT = "wake_constant"
CONF_WAKE_ONLY_IF_RUNNING = "wake_only_if_running"
CONF_MANUAL_START = "manual_start"
MANUAL_START_OPTIONS = ["constant", "multi", "no_fan", "nothing"]

# --- Safety ---------------------------------------------------------------------------------
CONF_WINDOWS_LABEL = "windows_label"
CONF_WINDOWS_ENTITIES = "windows_entities"
CONF_WINDOWS_DELAY = "windows_delay"  # seconds
CONF_WINDOWS_RUN_MODE_OFF = "windows_run_mode_off"
CONF_TOO_WARM_MARGIN = "too_warm_margin"
CONF_TOO_WARM_DELAY = "too_warm_delay"  # minutes
CONF_TOO_WARM_RUN_MODE_OFF = "too_warm_run_mode_off"
CONF_FAN_STOP_DELAY = "fan_stop_delay"  # seconds
CONF_FAN_STOP_RUN_MODE_OFF = "fan_stop_run_mode_off"
CONF_GUARD_WINDOWS = "guard_windows"
CONF_GUARD_ALARM_ENTITY = "guard_alarm_entity"
CONF_GUARD_ALARM_STATES = "guard_alarm_states"
ALARM_STATES = [
    "disarmed",
    "armed_home",
    "armed_away",
    "armed_night",
    "armed_vacation",
    "armed_custom_bypass",
]

# --- Shades ---------------------------------------------------------------------------------
CONF_OPEN_SHADES = "open_shades"  # [{entity, position}]
CONF_OPEN_WHEN = "open_when"
CONF_CLOSE_SHADES = "close_shades"  # [{entity, position}]; 0 = closed
CONF_CLOSE_WHEN = "close_when"
CONF_ASK_TIMEOUT = "ask_timeout"  # minutes
OPEN_WHEN = ["always", "after_sunset", "never"]
CLOSE_WHEN = ["always", "ask", "never"]
ASK_CLOSE_ACTION = "AIRSCAPE_CLOSE_SHADES"
ASK_CLOSE_TAG = "airscape_close_shades"

# --- Alarm ----------------------------------------------------------------------------------
CONF_DISARM_METHOD = "disarm_method"
CONF_DISARM_MODE = "disarm_mode"
CONF_DISARM_SKIP_ENTITY = "disarm_skip_entity"
CONF_ALARM_PANEL = "alarm_panel"
CONF_ALARM_CODE = "alarm_code"
CONF_DISARM_SCRIPT = "disarm_script"
DISARM_METHODS = ["none", "house_modes", "alarm_panel", "script"]
CONF_BYPASS_RUN_MODE = "bypass_run_mode"
CONF_BYPASS_FAN = "bypass_fan"

# --- Watchdog and hibernate ------------------------------------------------------------------
CONF_WATCHDOG = "watchdog"
CONF_WATCHDOG_DELAY = "watchdog_delay"  # minutes offline before the alert
CONF_HIBERNATE_SCAN = "hibernate_scan_interval"  # seconds
CONF_HIBERNATE_STOP_FAN = "hibernate_stop_fan"
CONF_HIBERNATE_WATCHDOG = "hibernate_watchdog"
CONF_SEASONS = "seasons"  # [{start: "MM-DD", end: "MM-DD"}], the end is the last day of the season
CONF_SEASON_START = "season_start_action"
CONF_SEASON_END = "season_end_action"
CONF_SEASON_TIME = "season_time"
SEASON_ACTIONS = ["remind", "auto", "none"]
CONF_HINT = "hint_enabled"
CONF_HINT_DAYS = "hint_days"
CONF_HINT_OF = "hint_of"
CONF_HINT_INDOOR = "hint_indoor_min"
CONF_HINT_FROM = "hint_from"
CONF_HINT_TO = "hint_to"
CONF_IDLE = "idle_enabled"
CONF_IDLE_DAYS = "idle_days"
SNOOZE_DAYS = 7  # "remind me in a week", and the least time between two hints
BTN_WAKE = "AIRSCAPE_WAKE"
BTN_LATER = "AIRSCAPE_LATER"
BTN_HIBERNATE = "AIRSCAPE_HIBERNATE"
BTN_NOT_YET = "AIRSCAPE_NOT_YET"

# --- Notifications -------------------------------------------------------------------------------------------------------------------------------------------------
CONF_NOTIFY_TARGETS = "notify_targets"
CONF_NOTIFY_SAFETY = "notify_safety"
CONF_NOTIFY_BYPASS = "notify_bypass"
CONF_NOTIFY_BYPASS_FAN = "notify_bypass_fan"
CONF_NOTIFY_BLOCKED = "notify_blocked"

# Alerts: one notification each, sent Off / Once / Repeat. Repeat: every N minutes, at most M times, until the alert
# no longer applies or someone taps Acknowledge. key -> (option key, can repeat)
NOTIFY_MODES = ["off", "once", "repeat"]
ALERTS: dict[str, tuple[str, bool]] = {
    "safety": (CONF_NOTIFY_SAFETY, True),  # the window stop
    "too_warm": ("notify_too_warm", True),  # the temperature stop
    "blocked": (CONF_NOTIFY_BLOCKED, True),
    "cooling": ("notify_cooling", True),
    "bypass": (CONF_NOTIFY_BYPASS, True),
    "bypass_fan": (CONF_NOTIFY_BYPASS_FAN, True),
    "fan_started": ("notify_fan_started", True),
    "fan_stopped": ("notify_fan_stopped", True),
    "run_mode_on": ("notify_run_mode_on", True),
    "run_mode_off": ("notify_run_mode_off", True),
    "offline": ("notify_offline", True),  # the watchdog
    "hibernate_stop": ("notify_hibernate_stop", True),  # the fan started while hibernating
    "season": ("notify_season", False),  # season reminders and automatic changes
    "season_hint": ("notify_season_hint", False),  # the weather looks right: wake up?
    "idle_hint": ("notify_idle_hint", False),  # not used for a while: hibernate?
}
REPEAT_ALERTS = [a for a, (_, rep) in ALERTS.items() if rep]
# Alerts with a "cleared" message (their condition can end on its own in a way worth telling)
CLEARED_ALERTS = ["safety", "too_warm", "blocked", "cooling", "offline"]


def fallback_key(key: str) -> str | None:
    """The too-warm alert was part of the safety alert before 2026.12.15.9: until it's set, it uses those."""
    if key.startswith("notify_too_warm"):
        return "notify_safety" + key[len("notify_too_warm"):]
    if key.startswith("text_too_warm"):
        return "text_safety" + key[len("text_too_warm"):]
    return None
# When a repeating alert stops repeating: after the most times, or only when acknowledged (or no longer true)
REPEAT_STOP = ["max", "ack"]
CONF_DEFAULT_EVERY = "notify_default_every"
CONF_DEFAULT_MAX = "notify_default_max"
CONF_DEFAULT_STOP = "notify_default_stop"
ACK_ACTION = "AIRSCAPE_ACK_{}"  # .format(alert.upper())

# Texts. Placeholders: {reason} {run_mode} {entity} {speed} {indoor} {outdoor}
CONF_TEXT_SAFETY_TITLE = "text_safety_title"
CONF_TEXT_SAFETY = "text_safety"
CONF_TEXT_BLOCKED_TITLE = "text_blocked_title"
CONF_TEXT_BLOCKED = "text_blocked"
CONF_TEXT_BYPASS_ON_TITLE = "text_bypass_on_title"
CONF_TEXT_BYPASS_ON = "text_bypass_on"
CONF_TEXT_BYPASS_RESTORED_TITLE = "text_bypass_restored_title"
CONF_TEXT_BYPASS_RESTORED = "text_bypass_restored"
CONF_TEXT_ASK_TITLE = "text_ask_title"
CONF_TEXT_ASK = "text_ask"
CONF_TEXT_ASK_BUTTON = "text_ask_button"
TEXT_DEFAULTS = {
    CONF_TEXT_SAFETY_TITLE: "Airscape turned off",
    CONF_TEXT_SAFETY: "Reason: {reason}",
    "text_safety_cleared": "Airscape is running again.",
    "text_too_warm_title": "Airscape turned off",
    "text_too_warm": "Reason: {reason}",
    "text_too_warm_cleared": "Airscape is running again.",
    CONF_TEXT_BLOCKED_TITLE: "Airscape start blocked",
    CONF_TEXT_BLOCKED: "{reason}",
    "text_blocked_cleared": "Airscape can start now.",
    "text_cooling_title": "Airscape - cool outside",
    "text_cooling": "Outside {outdoor}°, inside {indoor}°. Turn on the fan?",
    "text_cooling_cleared": "It's no longer cooler outside.",
    CONF_TEXT_BYPASS_ON_TITLE: "Airscape - bypass on",
    CONF_TEXT_BYPASS_ON: "{entity} turned on - run mode {run_mode}",
    CONF_TEXT_BYPASS_RESTORED_TITLE: "Airscape - bypass restored",
    CONF_TEXT_BYPASS_RESTORED: (
        "{entity} was turned off while run mode is {run_mode}. Turned back on."
    ),
    "text_fan_started_title": "Airscape on",
    "text_fan_started": "The fan started at speed {speed}.",
    "text_fan_stopped_title": "Airscape off",
    "text_fan_stopped": "The fan stopped: {reason}.",
    "text_run_mode_on_title": "Airscape run mode {run_mode}",
    "text_run_mode_on": "Run mode turned on: {run_mode}.",
    "text_run_mode_off_title": "Airscape run mode Off",
    "text_run_mode_off": "Run mode turned off ({reason}).",
    CONF_TEXT_ASK_TITLE: "Airscape off - close the shades?",
    CONF_TEXT_ASK: "The fan has stopped ({reason}).",
    CONF_TEXT_ASK_BUTTON: "Close shades",
    "text_ack_button": "Acknowledge",
    "text_offline_title": "Airscape is offline",
    "text_offline": "The fan hasn't answered for {minutes} minutes.",
    "text_offline_cleared": "Airscape is back online.",
    "text_hibernate_stop_title": "Airscape turned off",
    "text_hibernate_stop": "The fan started while hibernating, so it was turned off.",
    "text_season_start_title": "Airscape season",
    "text_season_start": "The fan season starts today. Wake Airscape up?",
    "text_season_end_title": "Airscape season over",
    "text_season_end": "The fan season ended. Hibernate Airscape?",
    "text_season_auto_wake": "The fan season started: Airscape woke up.",
    "text_season_auto_hibernate": "The fan season ended: Airscape is hibernating.",
    "text_season_hint_title": "Airscape - fan weather",
    "text_season_hint": "Cool evenings and a warm house on {days} of the last {of} days. Wake Airscape up?",
    "text_idle_hint_title": "Airscape not used",
    "text_idle_hint": "The fan hasn't run for {days} days. Hibernate Airscape?",
    "text_btn_wake": "Wake up",
    "text_btn_later": "Remind me in a week",
    "text_btn_hibernate": "Hibernate now",
    "text_btn_not_yet": "Not yet",
}
EVENT_TYPES = [
    "hibernate_on",
    "hibernate_off",
    "fan_offline",
    "fan_online",
    "run_mode_on",
    "run_mode_off",
    "fan_started",
    "fan_stopped",
    "safety_stop",
    "cooling_available",
    "start_blocked",
]
ACTION_PREFIX = "actions_"
# How an event's own actions run: written here (YAML), a script, or an automation. Keys: actions_<event>_how,
# actions_<event>_script, actions_<event>_automation, actions_<event>_skip_conditions
ACTION_HOW = ["yaml", "script", "automation"]

# --- Defaults -------------------------------------------------------------------------------
DEFAULTS: dict[str, Any] = {
    CONF_MINIMUM_SPEED: DEFAULT_MINIMUM_SPEED,
    CONF_SCAN_INTERVAL: DEFAULT_SCAN_INTERVAL,
    CONF_MAX_SPEED: 0,
    CONF_DOOR_TIMEOUT: 90,
    CONF_FAILURES: 3,
    CONF_SIDEBAR: True,
    CONF_WATCHDOG: True,
    CONF_WATCHDOG_DELAY: 5,
    CONF_HIBERNATE_SCAN: 60,
    CONF_HIBERNATE_STOP_FAN: True,
    CONF_HIBERNATE_WATCHDOG: True,
    CONF_SEASONS: [],
    CONF_SEASON_START: "remind",
    CONF_SEASON_END: "auto",
    CONF_SEASON_TIME: "09:00:00",
    CONF_HINT: True,
    CONF_HINT_DAYS: 3,
    CONF_HINT_OF: 5,
    CONF_HINT_INDOOR: 74.0,
    CONF_HINT_FROM: "17:00:00",
    CONF_HINT_TO: "23:59:00",
    CONF_IDLE: True,
    CONF_IDLE_DAYS: 21,
    CONF_INDOOR_SENSORS: [],
    CONF_INDOOR_RULE: "average",
    CONF_OUTDOOR_SENSORS: [],
    CONF_OUTDOOR_RULE: "average",
    CONF_COOLING_MARGIN: 2.0,
    CONF_COOLING_MAX_OUTDOOR: None,
    CONF_PROGRAM_ENTITY: None,
    CONF_PROGRAM_STATE: "",
    CONF_PROGRAM_DELAY: 30,
    CONF_PROGRAM_IF_ALREADY: False,
    CONF_MULTI_STEPS: [
        {"speed": "low", "after": 0},
        {"speed": "medium", "after": 15},
        {"speed": "high", "after": 30},
    ],
    CONF_CONSTANT_ONLY_IF_OFF: True,
    CONF_WAKE_TIME: None,
    CONF_WAKE_WHEN: "time",
    CONF_WAKE_OFFSET: 0,
    CONF_WAKE_MULTI_STEPS: [
        {"speed": "medium", "after": 0},
        {"speed": "low", "after": 30},
    ],
    CONF_WAKE_CONSTANT: "low",
    CONF_WAKE_ONLY_IF_RUNNING: True,
    CONF_MANUAL_START: "constant",
    CONF_WINDOWS_LABEL: None,
    CONF_WINDOWS_ENTITIES: [],
    CONF_WINDOWS_DELAY: 3,
    CONF_WINDOWS_RUN_MODE_OFF: False,
    CONF_TOO_WARM_MARGIN: 0.0,
    CONF_TOO_WARM_DELAY: 5,
    CONF_TOO_WARM_RUN_MODE_OFF: True,
    CONF_FAN_STOP_DELAY: 30,
    CONF_FAN_STOP_RUN_MODE_OFF: True,
    CONF_GUARD_WINDOWS: True,
    CONF_GUARD_ALARM_ENTITY: None,
    CONF_GUARD_ALARM_STATES: ["disarmed"],
    CONF_OPEN_SHADES: [],
    CONF_OPEN_WHEN: "always",
    CONF_CLOSE_SHADES: [],
    CONF_CLOSE_WHEN: "ask",
    CONF_ASK_TIMEOUT: 5,
    CONF_DISARM_METHOD: "none",
    CONF_DISARM_MODE: "Disarmed",
    CONF_DISARM_SKIP_ENTITY: None,
    CONF_ALARM_PANEL: None,
    CONF_ALARM_CODE: "",
    CONF_DISARM_SCRIPT: None,
    CONF_BYPASS_RUN_MODE: [],
    CONF_BYPASS_FAN: [],
    CONF_NOTIFY_TARGETS: [],
    CONF_NOTIFY_SAFETY: "once",
    CONF_NOTIFY_BYPASS: "once",
    CONF_NOTIFY_BYPASS_FAN: "once",
    CONF_NOTIFY_BLOCKED: "once",
    "notify_too_warm": "once",
    "notify_cooling": "off",
    "notify_offline": "repeat",
    "notify_hibernate_stop": "once",
    "notify_season": "once",
    "notify_season_hint": "once",
    "notify_idle_hint": "once",
    "notify_fan_started": "off",
    "notify_fan_stopped": "off",
    "notify_run_mode_on": "off",
    "notify_run_mode_off": "off",
    CONF_DEFAULT_EVERY: 10,
    CONF_DEFAULT_MAX: 6,
    CONF_DEFAULT_STOP: "max",
    # Per alert: empty / None / "default" = the global default
    **{f"notify_{a}_targets": [] for a in ALERTS},
    **{f"notify_{a}_every": None for a in ALERTS},
    **{f"notify_{a}_max": None for a in ALERTS},
    **{f"notify_{a}_stop": "default" for a in ALERTS},
    **{f"notify_{a}_cleared": a == "offline" for a in CLEARED_ALERTS},
    "notify_ask_targets": [],
    **TEXT_DEFAULTS,
    **{f"{ACTION_PREFIX}{t}": [] for t in EVENT_TYPES},
    **{f"{ACTION_PREFIX}{t}_how": "yaml" for t in EVENT_TYPES},
    **{f"{ACTION_PREFIX}{t}_script": None for t in EVENT_TYPES},
    **{f"{ACTION_PREFIX}{t}_automation": None for t in EVENT_TYPES},
    **{f"{ACTION_PREFIX}{t}_skip_conditions": False for t in EVENT_TYPES},
}

# Services
SERVICE_SPEED_UP = "speed_up"
SERVICE_SLOW_DOWN = "slow_down"
SERVICE_TURN_ON_TO_MINIMUM = "turn_on_to_minimum"
