"""Constants for the Airscape (Ltek) integration."""

from __future__ import annotations

DOMAIN = "airscape"
VERSION = "2026.12.14.1"

# Options
CONF_MINIMUM_SPEED = "minimum_speed"
CONF_SCAN_INTERVAL = "scan_interval"
CONF_MAX_SPEED = "max_speed"  # 0 = from the model

DEFAULT_MINIMUM_SPEED = 1
DEFAULT_SCAN_INTERVAL = 5
MIN_SCAN_INTERVAL = 5
MAX_SCAN_INTERVAL = 3600

# A poll may fail now and then (the fan drops a request while busy). Entities only go
# unavailable after this many failures in a row.
FAILURES_BEFORE_UNAVAILABLE = 3

# Run modes. The state is the label itself, so automations and templates that compared the
# old input_select's state keep working unchanged.
RUN_MODE_OFF = "Off"
RUN_MODE_MULTI = "Multi Speed"
RUN_MODE_CONSTANT = "Constant"
RUN_MODE_NO_FAN = "No Fan"
RUN_MODES = [RUN_MODE_OFF, RUN_MODE_MULTI, RUN_MODE_CONSTANT, RUN_MODE_NO_FAN]

# Speed presets: key -> default
SPEED_PRESETS: dict[str, int] = {
    "low_speed": 2,
    "medium_speed": 5,
    "high_speed": 8,
    "constant_speed": 5,
}

# Services
SERVICE_SPEED_UP = "speed_up"
SERVICE_SLOW_DOWN = "slow_down"
SERVICE_TURN_ON_TO_MINIMUM = "turn_on_to_minimum"
