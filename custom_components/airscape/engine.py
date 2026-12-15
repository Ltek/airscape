"""The run-mode engine: programs, safety stops, shades, alarm, bypass and action lists.

The engine owns the run mode, the speed presets and the safety switches (the entities show and
change them). It watches the fan (through the coordinator) and the house (through state
listeners), and acts.

Rules it keeps:
- A program step only runs while the run mode is the one the program started in and no safety
  stop has happened since; any change cancels the program at once.
- After a safety stop the fan is never restarted by the integration until the run mode changes or
  someone starts the fan.
- Safety stops run here, not in an automation, so a long notification wait can never hold them up.
"""

from __future__ import annotations

import logging
import statistics
from collections import deque
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any

from homeassistant.const import (
    ATTR_UNIT_OF_MEASUREMENT,
    STATE_UNAVAILABLE,
    STATE_UNKNOWN,
    UnitOfTemperature,
)
from homeassistant.core import (
    CALLBACK_TYPE,
    Context,
    Event,
    EventStateChangedData,
    HomeAssistant,
    callback,
)
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.event import (
    async_call_later,
    async_track_point_in_utc_time,
    async_track_state_change_event,
    async_track_time_change,
)
from homeassistant.helpers.script import Script, async_validate_actions_config
from homeassistant.helpers.sun import get_astral_event_next
from homeassistant.util import dt as dt_util
from homeassistant.util.unit_conversion import TemperatureConverter

from .const import (
    ACK_ACTION,
    ACTION_PREFIX,
    ALERTS,
    ASK_CLOSE_ACTION,
    ASK_CLOSE_TAG,
    CLEARED_ALERTS,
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
    CONF_DEFAULT_EVERY,
    CONF_DEFAULT_MAX,
    CONF_DEFAULT_STOP,
    CONF_DISARM_METHOD,
    CONF_DISARM_MODE,
    CONF_DISARM_SCRIPT,
    CONF_DISARM_SKIP_ENTITY,
    CONF_FAN_STOP_DELAY,
    CONF_FAN_STOP_RUN_MODE_OFF,
    CONF_GUARD_ALARM_ENTITY,
    CONF_GUARD_ALARM_STATES,
    CONF_GUARD_WINDOWS,
    CONF_INDOOR_RULE,
    CONF_INDOOR_SENSORS,
    CONF_MANUAL_START,
    CONF_MULTI_STEPS,
    CONF_NOTIFY_TARGETS,
    CONF_OPEN_SHADES,
    CONF_OPEN_WHEN,
    CONF_OUTDOOR_RULE,
    CONF_OUTDOOR_SENSORS,
    CONF_PROGRAM_DELAY,
    CONF_PROGRAM_ENTITY,
    CONF_PROGRAM_IF_ALREADY,
    CONF_PROGRAM_STATE,
    CONF_TEXT_ASK,
    CONF_TEXT_ASK_BUTTON,
    CONF_TEXT_ASK_TITLE,
    CONF_TEXT_BLOCKED,
    CONF_TEXT_BLOCKED_TITLE,
    CONF_TEXT_BYPASS_ON,
    CONF_TEXT_BYPASS_ON_TITLE,
    CONF_TEXT_BYPASS_RESTORED,
    CONF_TEXT_BYPASS_RESTORED_TITLE,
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
    DEFAULTS,
    DOMAIN,
    EVENT,
    EVENT_TYPES,
    RUN_MODE_CONSTANT,
    RUN_MODE_MULTI,
    RUN_MODE_NO_FAN,
    RUN_MODE_OFF,
    RUN_MODES,
    SPEED_PRESETS,
    fallback_key,
)
from .season import SeasonMixin

_LOGGER = logging.getLogger(__name__)

LOG_SIZE = 50
OPEN_STATES = {"on", "open", "opening"}
UNKNOWN_STATES = {STATE_UNAVAILABLE, STATE_UNKNOWN, "", None}

SAFETY_WINDOWS = "safety_windows"
SAFETY_TOO_WARM = "safety_too_warm"


class Hold:
    """Calls `action` once a condition has been true for `seconds` (again after it was false)."""

    def __init__(self, hass: HomeAssistant, seconds: float, action: Callable[[], Any]) -> None:
        self.hass = hass
        self.seconds = seconds
        self.action = action
        self._cancel: CALLBACK_TYPE | None = None
        self.since: datetime | None = None
        self.fired = False

    @callback
    def update(self, condition: bool) -> None:
        if not condition:
            self.reset()
            return
        if self.since is None:
            self.since = dt_util.utcnow()
            if self.seconds <= 0:
                self._fire(None)
            else:
                self._cancel = async_call_later(self.hass, self.seconds, self._fire)

    @callback
    def set_seconds(self, seconds: float) -> None:
        """Change the delay; a hold already counting keeps the time it has had."""
        if seconds == self.seconds:
            return
        self.seconds = seconds
        if self.since is None or self.fired:
            return
        if self._cancel:
            self._cancel()
            self._cancel = None
        remaining = seconds - self.held_for()
        if remaining <= 0:
            self._fire(None)
        else:
            self._cancel = async_call_later(self.hass, remaining, self._fire)

    @callback
    def _fire(self, _now: datetime | None) -> None:
        self._cancel = None
        if not self.fired:
            self.fired = True
            self.action()

    @callback
    def held_for(self) -> float:
        """Seconds the condition has been true (0 when false)."""
        return 0.0 if self.since is None else (dt_util.utcnow() - self.since).total_seconds()

    @callback
    def reset(self) -> None:
        if self._cancel:
            self._cancel()
            self._cancel = None
        self.since = None
        self.fired = False


@dataclass
class Program:
    """A running sequence of speed steps."""

    name: str  # "Sleep" / "Wake"
    run_mode: str
    steps: list[dict[str, Any]]
    require_running: bool = False
    index: int = 0
    next_at: datetime | None = None
    cancel: CALLBACK_TYPE | None = None


class AirscapeEngine(SeasonMixin):
    """Everything the integration does on its own."""

    def __init__(self, hass: HomeAssistant, coordinator) -> None:
        self.hass = hass
        self.coordinator = coordinator
        self.entry = coordinator.config_entry
        self.run_mode: str = RUN_MODE_OFF
        self.presets: dict[str, float] = {k: float(v) for k, v in SPEED_PRESETS.items()}
        self.safety: dict[str, bool] = {SAFETY_WINDOWS: True, SAFETY_TOO_WARM: True}
        self.log: deque[dict[str, Any]] = deque(maxlen=LOG_SIZE)
        self.last_stop: dict[str, Any] | None = None
        self.program: Program | None = None
        self.blocked_reason: str | None = None  # set by a safety stop
        self.indoor: float | None = None
        self.outdoor: float | None = None
        self.indoor_used: list[str] = []
        self.outdoor_used: list[str] = []
        self.windows: list[str] = []
        self.windows_open: bool | None = None
        self.cooling_available: bool | None = None
        self._listeners: list[Callable[[], None]] = []
        self._unsubs: list[CALLBACK_TYPE] = []
        self._scripts: dict[str, Script] = {}
        self._prev_speed: int | None = None
        self._prev_timer: int = 0
        self._stop_reason: str | None = None
        self._started_by_us = False
        self._ask_unsub: list[CALLBACK_TYPE] = []
        self._program_hold = Hold(hass, 0, self._program_trigger)
        self._windows_hold = Hold(hass, 0, self._windows_closed)
        self._warm_hold = Hold(hass, 0, self._too_warm)
        self._stop_hold = Hold(hass, 0, self._fan_stopped)
        self._started = False
        self._program_key: tuple = ()
        self._season_init()
        self._sun_wake: CALLBACK_TYPE | None = None
        self._repeats: dict[str, dict[str, Any]] = {}
        self._once: dict[str, dict[str, Any]] = {}
        self._ack_unsub: CALLBACK_TYPE | None = None
        self.next_wake: datetime | None = None

    # ------------------------------------------------------------------ options / listeners
    def opt(self, key: str) -> Any:
        old = fallback_key(key)
        if old and key not in self.entry.options and old in self.entry.options:
            return self.opt(old)
        value = self.entry.options.get(key, DEFAULTS.get(key))
        return DEFAULTS.get(key) if value is None and key in DEFAULTS else value

    def text(self, key: str, **values: Any) -> str:
        """A notification text from the options, with {reason} {run_mode} {entity} filled in."""
        template = str(self.opt(key) or "")
        fields = {
            "reason": "",
            "run_mode": self.run_mode,
            "entity": "",
            "speed": self.speed,
            "indoor": "?" if self.indoor is None else self.indoor,
            "outdoor": "?" if self.outdoor is None else self.outdoor,
            **values,
        }
        try:
            return template.format_map(fields)
        except (KeyError, ValueError, IndexError):
            return template

    @callback
    def add_listener(self, update: Callable[[], None]) -> CALLBACK_TYPE:
        self._listeners.append(update)

        @callback
        def remove() -> None:
            if update in self._listeners:
                self._listeners.remove(update)

        return remove

    @callback
    def _changed(self) -> None:
        for update in list(self._listeners):
            update()

    @callback
    def record(self, kind: str, text: str) -> None:
        """Add a line to the integration's own log."""
        self.log.appendleft({"time": dt_util.utcnow().isoformat(), "kind": kind, "text": text})
        _LOGGER.debug("%s: %s", kind, text)
        self._changed()

    # ------------------------------------------------------------------ start / stop
    async def async_start(self) -> None:
        self._program_key = self._program_config()
        await self._season_start()
        await self._async_setup_watchers()
        self._started = True
        self._evaluate_house(initial=True)
        self._fan_update()

    async def async_reconfigure(self) -> None:
        """Apply changed options without losing what runs now (program, holds, log)."""
        for unsub in self._unsubs:
            unsub()
        self._unsubs.clear()
        self._scripts.clear()
        program_changed = self._program_config() != self._program_key
        self._program_key = self._program_config()
        if program_changed:
            self._program_hold.reset()
        await self._async_setup_watchers()
        self.record("settings", "Settings changed")
        self._evaluate_house(initial=program_changed)
        self._fan_update()

    def _program_config(self) -> tuple:
        return (self.opt(CONF_PROGRAM_ENTITY), self.opt(CONF_PROGRAM_STATE))

    async def _async_setup_watchers(self) -> None:
        hass = self.hass
        self._program_hold.set_seconds(float(self.opt(CONF_PROGRAM_DELAY)) * 60)
        self._windows_hold.set_seconds(float(self.opt(CONF_WINDOWS_DELAY)))
        self._warm_hold.set_seconds(float(self.opt(CONF_TOO_WARM_DELAY)) * 60)
        self._stop_hold.set_seconds(float(self.opt(CONF_FAN_STOP_DELAY)))

        for event_type in EVENT_TYPES:
            sequence = self.opt(f"{ACTION_PREFIX}{event_type}") or []
            if (self.opt(f"{ACTION_PREFIX}{event_type}_how") or "yaml") != "yaml":
                continue
            if sequence:
                try:
                    sequence = await async_validate_actions_config(
                        hass, cv.SCRIPT_SCHEMA(sequence)
                    )
                except Exception as err:  # noqa: BLE001 - a bad list must not stop the fan
                    self.record("error", f"The {event_type} actions are not valid: {err}")
                    continue
                self._scripts[event_type] = Script(
                    hass,
                    sequence,
                    f"Airscape: {event_type.replace('_', ' ')}",
                    DOMAIN,
                    script_mode="parallel",
                    max_runs=10,
                    logger=_LOGGER,
                )

        self.windows = self._resolve_windows()
        watched = set(self.windows)
        watched |= set(self.opt(CONF_INDOOR_SENSORS) or [])
        watched |= set(self.opt(CONF_OUTDOOR_SENSORS) or [])
        watched |= set(self._bypass_entities(all_=True))
        if self.opt(CONF_PROGRAM_ENTITY):
            watched.add(self.opt(CONF_PROGRAM_ENTITY))
        if self.opt(CONF_GUARD_ALARM_ENTITY):  # a refused start's alert clears when the alarm allows it
            watched.add(self.opt(CONF_GUARD_ALARM_ENTITY))
        if watched:
            self._unsubs.append(
                async_track_state_change_event(hass, sorted(watched), self._state_changed)
            )
        wake_when = self.opt(CONF_WAKE_WHEN) or "time"
        wake = self.opt(CONF_WAKE_TIME)
        if wake_when == "time" and wake:
            h, m, sec = (int(x) for x in (str(wake).split(":") + ["0", "0"])[:3])
            self._unsubs.append(
                async_track_time_change(hass, self._wake, hour=h, minute=m, second=sec)
            )
        elif wake_when in ("dawn", "sunrise"):
            self._schedule_sun_wake()
            self._unsubs.append(self._cancel_sun_wake)
        self._unsubs.append(self.coordinator.async_add_listener(self._fan_update))
        self._season_watchers()

    @callback
    def async_stop(self) -> None:
        self._season_stop()
        for state in self._repeats.values():
            if state["cancel"]:
                state["cancel"]()
        self._repeats.clear()
        if self._ack_unsub:
            self._ack_unsub()
            self._ack_unsub = None
        for unsub in self._unsubs:
            unsub()
        self._unsubs.clear()
        self._cancel_ask()
        self._cancel_program(None)
        for hold in (self._program_hold, self._windows_hold, self._warm_hold, self._stop_hold):
            hold.reset()
        self._started = False

    def _resolve_windows(self) -> list[str]:
        entities = list(self.opt(CONF_WINDOWS_ENTITIES) or [])
        label = self.opt(CONF_WINDOWS_LABEL)
        if label:
            registry = er.async_get(self.hass)
            for entry in er.async_entries_for_label(registry, label):
                if entry.domain in ("binary_sensor", "cover") and entry.entity_id not in entities:
                    entities.append(entry.entity_id)
        return entities

    # ------------------------------------------------------------------ restore (from entities)
    @callback
    def restore_run_mode(self, value: str) -> None:
        if value in RUN_MODES:
            self.run_mode = value

    @callback
    def restore_preset(self, key: str, value: float) -> None:
        self.presets[key] = value

    @callback
    def restore_safety(self, key: str, value: bool) -> None:
        self.safety[key] = value

    # ------------------------------------------------------------------ user-facing setters
    async def async_set_run_mode(self, value: str, reason: str = "Set") -> None:
        if value not in RUN_MODES:
            raise HomeAssistantError(f"Unknown run mode {value}")
        previous = self.run_mode
        if value == previous:
            return
        if self.hibernating and value != RUN_MODE_OFF:
            raise HomeAssistantError("Airscape is hibernating: wake it up first")
        self.run_mode = value
        self.blocked_reason = None
        self._cancel_program(f"Run mode changed to {value}")
        self.record("run_mode", f"Run mode {previous} → {value} ({reason})")
        self._changed()
        if previous == RUN_MODE_OFF:
            await self._run_mode_on(previous)
        elif value == RUN_MODE_OFF:
            for name in ("run_mode_on", "bypass", "bypass_fan"):
                await self.clear_alert(name, "Run mode turned off")
            await self.alert(
                "run_mode_off", "text_run_mode_off_title", "text_run_mode_off", reason=reason
            )
            await self._fire("run_mode_off", previous=previous, reason=reason)
        if value != RUN_MODE_OFF:
            await self._keep_bypass_on()
            if (
                value in (RUN_MODE_MULTI, RUN_MODE_CONSTANT)
                and self.opt(CONF_PROGRAM_IF_ALREADY)
                and self._program_hold.fired
            ):
                await self._start_sleep_program()

    @callback
    def set_preset(self, key: str, value: float) -> None:
        self.presets[key] = value
        self._changed()

    @callback
    def set_safety(self, key: str, value: bool) -> None:
        self.safety[key] = value
        self.record("safety", f"{_SAFETY_NAMES[key]} {'on' if value else 'off'}")
        if value:
            self._evaluate_house()

    def preset_speed(self, name: str) -> int:
        """A preset by short name (low / medium / high / constant)."""
        return int(round(self.presets.get(f"{name}_speed", 0)))

    # ------------------------------------------------------------------ fan commands
    @property
    def speed(self) -> int:
        return int((self.coordinator.data or {}).get("fanspd") or 0)

    async def async_check_start(self, source: str) -> None:
        """Refuse a start that the guards don't allow. Raises HomeAssistantError."""
        if self.hibernate_stops_fan:
            self.record("blocked", f"Start refused ({source}): hibernating")
            raise HomeAssistantError("Airscape is hibernating: wake it up first")
        reason = self._start_blocked_reason()
        if reason is None:
            return
        self.record("blocked", f"Start refused ({source}): {reason}")
        await self.alert("blocked", CONF_TEXT_BLOCKED_TITLE, CONF_TEXT_BLOCKED, reason=reason)
        await self._fire("start_blocked", reason=reason)
        raise HomeAssistantError(f"Airscape start blocked: {reason}")

    def _start_blocked_reason(self) -> str | None:
        if self.opt(CONF_GUARD_WINDOWS) and self.windows and self.windows_open is False:
            return "All windows are closed"
        alarm = self.opt(CONF_GUARD_ALARM_ENTITY)
        if alarm:
            state = self.hass.states.get(alarm)
            allowed = self.opt(CONF_GUARD_ALARM_STATES) or []
            if state is None or state.state not in allowed:
                return f"Alarm is {state.state if state else 'unknown'}"
        return None

    async def async_set_speed(self, speed: int, source: str, check: bool = True) -> None:
        """Set the speed from Home Assistant (entities, programs)."""
        client = self.coordinator.client
        if speed <= 0:
            await self.async_turn_off("Turned off in Home Assistant")
            return
        if self.speed == 0:
            if check:
                await self.async_check_start(source)
            self._started_by_us = source.startswith("program")
        await self.coordinator.async_run(lambda: client.async_set_speed(speed))

    async def async_turn_off(self, reason: str) -> None:
        self._stop_reason = reason
        await self.coordinator.async_run(self.coordinator.client.async_turn_off)

    # ------------------------------------------------------------------ fan transitions
    @callback
    def _fan_update(self) -> None:
        self._watchdog_update()
        data = self.coordinator.data or {}
        speed = int(data.get("fanspd") or 0)
        prev = self._prev_speed
        timer = int(data.get("timeremaining") or 0)
        self._prev_speed = speed
        if prev is None:
            self._prev_timer = timer
            if speed == 0:
                self._stop_hold.update(False)
            return
        if prev == 0 and speed > 0:
            self.hass.async_create_task(self._fan_started(), eager_start=False)
        elif prev > 0 and speed == 0:
            reason = self._stop_reason
            if reason is None:
                poll = float(self.coordinator.update_interval.total_seconds()) / 60
                reason = (
                    "Timer ended"
                    if 0 < self._prev_timer <= poll + 1
                    else "Turned off at the fan"
                )
            self._stop_reason = None
            self.last_stop = {"reason": reason, "time": dt_util.utcnow().isoformat()}
            self.record("stop", f"Fan stopped: {reason}")
            self.hass.async_create_task(self.clear_alert("fan_started", "Fan stopped"), eager_start=False)
            self._cancel_program("Fan stopped")
            self._stop_hold.reset()
            self._stop_hold.update(True)
        self._prev_timer = timer

    async def _fan_started(self) -> None:
        by_us = self._started_by_us
        self._started_by_us = False
        self._stop_hold.reset()
        if not by_us:
            # Someone started it: a safety block no longer applies.
            self.blocked_reason = None
        self.record("start", f"Fan started at speed {self.speed}")
        self._season_track_house()
        if self.hibernating:
            if await self._hibernate_fan_started():
                return
        # Started while every window was already closed: stop it again (safety).
        # (Too warm only acts when it becomes too warm, as the automation it replaces did.)
        if self._windows_hold.fired:
            self._windows_closed()
        start_mode = {
            "constant": RUN_MODE_CONSTANT,
            "multi": RUN_MODE_MULTI,
            "no_fan": RUN_MODE_NO_FAN,
        }.get(self.opt(CONF_MANUAL_START))
        if self.run_mode == RUN_MODE_OFF and start_mode and not self.hibernating:
            await self.async_set_run_mode(start_mode, "Fan started")
        await self._keep_bypass_on()
        for name in ("safety", "too_warm", "blocked"):
            await self.clear_alert(name, "Fan started", cleared=True)
        await self.clear_alert("cooling", "Fan started")
        await self.clear_alert("fan_stopped", "Fan started")
        await self.alert("fan_started", "text_fan_started_title", "text_fan_started")
        await self._fire("fan_started")

    @callback
    def _fan_stopped(self) -> None:
        """The fan has been off for the fan-stop delay."""
        self.hass.async_create_task(self._async_fan_stopped(), eager_start=False)

    async def _async_fan_stopped(self) -> None:
        reason = (self.last_stop or {}).get("reason", "")
        if self.opt(CONF_FAN_STOP_RUN_MODE_OFF) and self.run_mode != RUN_MODE_OFF:
            await self.async_set_run_mode(RUN_MODE_OFF, f"Fan stopped: {reason}")
        await self._close_shades_after_stop()
        await self.alert("fan_stopped", "text_fan_stopped_title", "text_fan_stopped", reason=reason)
        await self._fire("fan_stopped", reason=reason)

    # ------------------------------------------------------------------ house state
    @callback
    def _state_changed(self, event: Event[EventStateChangedData]) -> None:
        entity_id = event.data["entity_id"]
        if entity_id in self._bypass_entities(all_=True):
            new = event.data["new_state"]
            if new is not None and new.state == "off":
                self.hass.async_create_task(self._bypass_turned_off(entity_id), eager_start=False)
        self._evaluate_house()

    @callback
    def _evaluate_house(self, initial: bool = False) -> None:
        if not self._started:
            return
        # Temperatures
        self.indoor, self.indoor_used = self._combine(
            self.opt(CONF_INDOOR_SENSORS), self.opt(CONF_INDOOR_RULE)
        )
        self.outdoor, self.outdoor_used = self._combine(
            self.opt(CONF_OUTDOOR_SENSORS), self.opt(CONF_OUTDOOR_RULE)
        )
        # Windows: only entities with a known state count; none known = unknown.
        known = [
            s.state
            for e in self.windows
            if (s := self.hass.states.get(e)) is not None and s.state not in UNKNOWN_STATES
        ]
        self.windows_open = None if not known else any(st in OPEN_STATES for st in known)
        # Cooling available
        cooling: bool | None = None
        if self.outdoor is not None:
            cooling = True
            if self.indoor is not None:
                cooling = self.outdoor <= self.indoor - float(self.opt(CONF_COOLING_MARGIN))
            limit = self.opt(CONF_COOLING_MAX_OUTDOOR)
            if limit not in (None, ""):
                cooling = cooling and self.outdoor <= float(limit)
        if cooling and self.cooling_available is False and not initial and not self.hibernating:
            self.hass.async_create_task(self._cooling_now(), eager_start=False)
        elif not cooling and self.cooling_available and ("cooling" in self._repeats or "cooling" in self._once):
            self.hass.async_create_task(
                self.clear_alert("cooling", "No longer cooler outside", cleared=True),
                eager_start=False,
            )
        self.cooling_available = cooling
        self._season_track_house()
        if ("blocked" in self._repeats or "blocked" in self._once) and self._start_blocked_reason() is None:
            self.hass.async_create_task(
                self.clear_alert("blocked", "The fan can start", cleared=True), eager_start=False
            )

        # Holds
        self._windows_hold.update(self.windows_open is False)
        warm = (
            self.outdoor is not None
            and self.indoor is not None
            and self.outdoor > self.indoor + float(self.opt(CONF_TOO_WARM_MARGIN))
        )
        self._warm_hold.update(warm)
        program_entity = self.opt(CONF_PROGRAM_ENTITY)
        if program_entity:
            state = self.hass.states.get(program_entity)
            holds = state is not None and state.state == self.opt(CONF_PROGRAM_STATE)
            if initial and holds:
                # Already in that state at startup: don't run a program for an old change.
                self._program_hold.since = dt_util.utcnow()
                self._program_hold.fired = True
            else:
                self._program_hold.update(holds)
        self._changed()

    def _combine(self, sensors: list[str] | None, rule: str) -> tuple[float | None, list[str]]:
        unit = self.hass.config.units.temperature_unit
        values: list[float] = []
        used: list[str] = []
        for entity_id in sensors or []:
            state = self.hass.states.get(entity_id)
            if state is None or state.state in UNKNOWN_STATES:
                continue
            try:
                value = float(state.state)
            except ValueError:
                continue
            source_unit = state.attributes.get(ATTR_UNIT_OF_MEASUREMENT)
            if source_unit in (UnitOfTemperature.CELSIUS, UnitOfTemperature.FAHRENHEIT) and (
                source_unit != unit
            ):
                value = TemperatureConverter.convert(value, source_unit, unit)
            values.append(value)
            used.append(entity_id)
            if rule == "first":
                break
        if not values:
            return None, []
        if rule == "highest":
            result = max(values)
        elif rule == "lowest":
            result = min(values)
        elif rule == "median":
            result = statistics.median(values)
        elif rule == "first":
            result = values[0]
        else:
            result = statistics.fmean(values)
        return round(result, 1), used

    # ------------------------------------------------------------------ safety stops
    @callback
    def _windows_closed(self) -> None:
        if self.safety.get(SAFETY_WINDOWS) and self.speed > 0:
            self.hass.async_create_task(
                self._safety_stop(
                    "All windows closed",
                    run_mode_off=bool(self.opt(CONF_WINDOWS_RUN_MODE_OFF)),
                    alert="safety",
                ),
                eager_start=False,
            )

    @callback
    def _too_warm(self) -> None:
        if self.safety.get(SAFETY_TOO_WARM) and self.speed > 0:
            self.hass.async_create_task(
                self._safety_stop(
                    "Outdoor temp above indoor",
                    run_mode_off=bool(self.opt(CONF_TOO_WARM_RUN_MODE_OFF)),
                    alert="too_warm",
                ),
                eager_start=False,
            )

    async def _cooling_now(self) -> None:
        await self.alert("cooling", "text_cooling_title", "text_cooling")
        await self._fire("cooling_available")

    async def _safety_stop(self, reason: str, run_mode_off: bool, alert: str = "safety") -> None:
        self.blocked_reason = reason
        self._cancel_program(f"Safety stop: {reason}")
        self.record("safety", f"Safety stop: {reason}")
        await self.alert(alert, f"text_{alert}_title", f"text_{alert}", reason=reason)
        if run_mode_off and self.run_mode != RUN_MODE_OFF:
            await self.async_set_run_mode(RUN_MODE_OFF, f"Safety stop: {reason}")
            self.blocked_reason = reason
        try:
            await self.async_turn_off(reason)
        except HomeAssistantError as err:
            self.record("error", f"Safety stop could not turn the fan off: {err}")
        await self._fire("safety_stop", reason=reason)

    # ------------------------------------------------------------------ programs
    @callback
    def _program_trigger(self) -> None:
        if self.hibernating:
            return
        self.hass.async_create_task(self._start_sleep_program(), eager_start=False)

    async def _start_sleep_program(self) -> None:
        mode = self.run_mode
        if mode == RUN_MODE_MULTI:
            steps = list(self.opt(CONF_MULTI_STEPS) or [])
            self._begin_program(Program("Sleep", mode, steps), require_running=False)
        elif mode == RUN_MODE_CONSTANT:
            if self.opt(CONF_CONSTANT_ONLY_IF_OFF) and self.speed > 0:
                self.record("program", "Sleep: fan already running, constant speed not set")
                return
            self._begin_program(
                Program("Sleep", mode, [{"speed": "constant", "after": 0}]),
                require_running=False,
            )

    @callback
    def _schedule_sun_wake(self) -> None:
        """Wake at the next dawn or sunrise (plus the offset), then the one after, and so on."""
        self._cancel_sun_wake()
        event = self.opt(CONF_WAKE_WHEN)
        offset = timedelta(minutes=float(self.opt(CONF_WAKE_OFFSET) or 0))
        try:
            when = get_astral_event_next(self.hass, event, dt_util.utcnow(), offset)
        except Exception as err:  # noqa: BLE001 - e.g. no location set, or no dawn (far north)
            self.record("error", f"Wake at {event}: {err}")
            return
        self.next_wake = when

        @callback
        def fire(now: datetime) -> None:
            self._sun_wake = None
            self._wake(now)
            self._schedule_sun_wake()

        self._sun_wake = async_track_point_in_utc_time(self.hass, fire, when)

    @callback
    def _cancel_sun_wake(self) -> None:
        if getattr(self, "_sun_wake", None):
            self._sun_wake()
        self._sun_wake = None

    @callback
    def _wake(self, _now: datetime) -> None:
        if self.hibernating:
            return
        mode = self.run_mode
        if mode not in (RUN_MODE_MULTI, RUN_MODE_CONSTANT):
            return
        if self.speed == 0 and self.opt(CONF_WAKE_ONLY_IF_RUNNING):
            self.record("program", "Wake: fan is off, nothing to do")
            return
        if mode == RUN_MODE_MULTI:
            steps = list(self.opt(CONF_WAKE_MULTI_STEPS) or [])
        else:
            steps = [{"speed": self.opt(CONF_WAKE_CONSTANT), "after": 0}]
        self._begin_program(
            Program("Wake", mode, steps),
            require_running=bool(self.opt(CONF_WAKE_ONLY_IF_RUNNING)),
        )

    @callback
    def _begin_program(self, program: Program, require_running: bool) -> None:
        self._cancel_program(None)
        if not program.steps:
            return
        if self.blocked_reason:
            self.record("program", f"{program.name} not started: {self.blocked_reason}")
            return
        program.require_running = require_running
        self.program = program
        self.record("program", f"{program.name} program started ({program.run_mode})")
        self._schedule_step(program, 0)

    @callback
    def _schedule_step(self, program: Program, index: int) -> None:
        program.index = index
        delay = float(program.steps[index].get("after") or 0) * 60
        if index == 0 or delay <= 0:
            program.next_at = None
            self.hass.async_create_task(self._run_step(program, index), eager_start=False)
            return
        program.next_at = dt_util.utcnow() + timedelta(seconds=delay)

        @callback
        def due(_now: datetime) -> None:
            self.hass.async_create_task(self._run_step(program, index), eager_start=False)

        program.cancel = async_call_later(self.hass, delay, due)
        self._changed()

    async def _run_step(self, program: Program, index: int) -> None:
        if self.program is not program:
            return
        program.cancel = None
        program.next_at = None
        if self.run_mode != program.run_mode or self.blocked_reason:
            self._cancel_program("Run mode changed or safety stop")
            return
        needs_running = program.require_running or (index > 0 and program.name == "Sleep")
        if needs_running and self.speed == 0:
            self._cancel_program("Fan is off")
            return
        name = str(program.steps[index].get("speed"))
        speed = self.preset_speed(name)
        self.record("program", f"{program.name}: {name} (speed {speed})")
        try:
            await self.async_set_speed(speed, f"program {program.name}")
        except HomeAssistantError as err:
            self.record("program", f"{program.name} stopped: {err}")
            if self.program is program:
                self.program = None
            self._changed()
            return
        if self.program is not program:
            return
        if index + 1 < len(program.steps):
            self._schedule_step(program, index + 1)
        else:
            self.program = None
            self.record("program", f"{program.name} program finished")
        self._changed()

    @callback
    def _cancel_program(self, reason: str | None) -> None:
        program = self.program
        if program is None:
            return
        if program.cancel:
            program.cancel()
        self.program = None
        if reason:
            self.record("program", f"{program.name} program cancelled: {reason}")
        self._changed()

    def program_text(self) -> str:
        program = self.program
        if program is None:
            return "Idle"
        step = program.steps[program.index]
        if program.next_at is not None:
            when = dt_util.as_local(program.next_at).strftime("%H:%M")
            return f"{program.name}: {step.get('speed')} at {when}"
        return f"{program.name}: {step.get('speed')}"

    # ------------------------------------------------------------------ run mode turned on
    async def _run_mode_on(self, previous: str) -> None:
        await self._open_shades()
        await self._disarm()
        await self.clear_alert("cooling", "Run mode turned on")
        await self.clear_alert("run_mode_off", "Run mode turned on")
        await self.alert("run_mode_on", "text_run_mode_on_title", "text_run_mode_on")
        await self._fire("run_mode_on", previous=previous)

    async def _open_shades(self, forced: bool = False) -> None:
        when = self.opt(CONF_OPEN_WHEN)
        shades = _shade_list(self.opt(CONF_OPEN_SHADES), default_position=100)
        if not shades or (not forced and when == "never"):
            return
        if not forced and when == "after_sunset":
            sun = self.hass.states.get("sun.sun")
            if sun is None or sun.state != "below_horizon":
                return
        for entity_id, position in shades:
            await self._call(
                "cover", "set_cover_position", {"entity_id": entity_id, "position": position}
            )
        self.record("shades", f"Opened {len(shades)} shade(s)")

    async def async_open_shades(self) -> None:
        await self._open_shades(forced=True)

    async def async_close_shades(self) -> None:
        shades = _shade_list(self.opt(CONF_CLOSE_SHADES), default_position=0)
        if not shades:
            return
        closed = [entity for entity, position in shades if position <= 0]
        if closed:
            await self._call("cover", "close_cover", {"entity_id": closed})
        for entity_id, position in shades:
            if position > 0:
                await self._call(
                    "cover",
                    "set_cover_position",
                    {"entity_id": entity_id, "position": position},
                )
        self.record("shades", f"Closed {len(shades)} shade(s)")

    async def _close_shades_after_stop(self) -> None:
        if self.hibernating:
            return
        when = self.opt(CONF_CLOSE_WHEN)
        if not self.opt(CONF_CLOSE_SHADES) or when == "never":
            return
        if when == "always":
            await self.async_close_shades()
            return
        targets = list(self.opt("notify_ask_targets") or self.opt(CONF_NOTIFY_TARGETS) or [])
        if not targets:
            return
        self._cancel_ask()
        reason = (self.last_stop or {}).get("reason", "")
        await self.async_notify(
            self.text(CONF_TEXT_ASK_TITLE, reason=reason),
            self.text(CONF_TEXT_ASK, reason=reason),
            data={
                "actions": [
                    {"action": ASK_CLOSE_ACTION, "title": self.text(CONF_TEXT_ASK_BUTTON)}
                ],
                "tag": ASK_CLOSE_TAG,
                "sticky": "true",
            },
            targets=targets,
        )

        @callback
        def tapped(event: Event) -> None:
            if event.data.get("action") != ASK_CLOSE_ACTION:
                return
            self._cancel_ask()
            self.hass.async_create_task(self._closed_by_tap(), eager_start=False)

        @callback
        def timed_out(_now: datetime) -> None:
            self._cancel_ask()
            self.hass.async_create_task(self._clear_ask(), eager_start=False)

        self._ask_unsub = [
            self.hass.bus.async_listen("mobile_app_notification_action", tapped),
            async_call_later(self.hass, float(self.opt(CONF_ASK_TIMEOUT)) * 60, timed_out),
        ]

    async def _closed_by_tap(self) -> None:
        await self.async_close_shades()
        await self._clear_ask()

    async def _clear_ask(self) -> None:
        await self.async_notify(
            None,
            "clear_notification",
            data={"tag": ASK_CLOSE_TAG},
            targets=list(self.opt("notify_ask_targets") or self.opt(CONF_NOTIFY_TARGETS) or []),
        )

    @callback
    def _cancel_ask(self) -> None:
        for unsub in self._ask_unsub:
            unsub()
        self._ask_unsub = []

    async def _disarm(self) -> None:
        method = self.opt(CONF_DISARM_METHOD)
        if method == "house_modes":
            mode = self.opt(CONF_DISARM_MODE) or "Disarmed"
            skip = self.opt(CONF_DISARM_SKIP_ENTITY)
            if skip and (state := self.hass.states.get(skip)) and state.state == mode:
                return
            await self._call(
                "house_modes", "set_house_mode", {"mode": mode, "source": "automation"}
            )
            self.record("alarm", f"House mode set to {mode}")
        elif method == "alarm_panel":
            panel = self.opt(CONF_ALARM_PANEL)
            state = self.hass.states.get(panel) if panel else None
            if not panel or (state and state.state == "disarmed"):
                return
            data: dict[str, Any] = {"entity_id": panel}
            if self.opt(CONF_ALARM_CODE):
                data["code"] = self.opt(CONF_ALARM_CODE)
            await self._call("alarm_control_panel", "alarm_disarm", data)
            self.record("alarm", f"Disarmed {panel}")
        elif method == "script":
            script = self.opt(CONF_DISARM_SCRIPT)
            if script:
                await self._call("script", "turn_on", {"entity_id": script})
                self.record("alarm", f"Ran {script}")

    # ------------------------------------------------------------------ bypass
    def _bypass_entities(self, all_: bool = False) -> list[str]:
        """Bypass entities that should be on now (all_ = every configured one)."""
        by_mode = list(self.opt(CONF_BYPASS_RUN_MODE) or [])
        by_fan = list(self.opt(CONF_BYPASS_FAN) or [])
        if all_:
            return by_mode + [e for e in by_fan if e not in by_mode]
        wanted: list[str] = []
        if self.run_mode != RUN_MODE_OFF:
            wanted += by_mode + by_fan
        elif self.speed > 0:
            wanted += by_fan
        return list(dict.fromkeys(wanted))

    def _bypass_alert(self, entity_id: str) -> str:
        """The alert for this bypass switch: each list has its own setting."""
        return "bypass" if entity_id in (self.opt(CONF_BYPASS_RUN_MODE) or []) else "bypass_fan"

    async def _keep_bypass_on(self) -> None:
        if self.hibernating:
            return
        for entity_id in self._bypass_entities():
            state = self.hass.states.get(entity_id)
            if state is not None and state.state == "off":
                domain = entity_id.split(".", 1)[0]
                await self._call(domain, "turn_on", {"entity_id": entity_id})
                self.record("bypass", f"Turned on {entity_id}")
                await self.alert(
                    self._bypass_alert(entity_id),
                    CONF_TEXT_BYPASS_ON_TITLE,
                    CONF_TEXT_BYPASS_ON,
                    entity=_name(self.hass, entity_id),
                )

    async def _bypass_turned_off(self, entity_id: str) -> None:
        if self.hibernating or entity_id not in self._bypass_entities():
            return
        domain = entity_id.split(".", 1)[0]
        await self._call(domain, "turn_on", {"entity_id": entity_id})
        self.record("bypass", f"Turned {entity_id} back on")
        await self.alert(
            self._bypass_alert(entity_id),
            CONF_TEXT_BYPASS_RESTORED_TITLE,
            CONF_TEXT_BYPASS_RESTORED,
            entity=_name(self.hass, entity_id),
        )

    # ------------------------------------------------------------------ events, actions, notify
    async def _fire(self, event_type: str, **extra: Any) -> None:
        variables = {
            "type": event_type,
            "run_mode": self.run_mode,
            "speed": self.speed,
            "indoor": self.indoor,
            "outdoor": self.outdoor,
            "reason": "",
            "previous": None,
            **extra,
        }
        self.hass.bus.async_fire(EVENT, {"entry_id": self.entry.entry_id, **variables})
        how = self.opt(f"{ACTION_PREFIX}{event_type}_how") or "yaml"
        if how in ("script", "automation"):
            target = self.opt(f"{ACTION_PREFIX}{event_type}_{how}")
            if not target:
                return
            data: dict[str, Any] = {"entity_id": target, "variables": {"airscape": variables, **variables}}
            if how == "script":
                call = ("script", "turn_on", data)
            else:
                data["skip_condition"] = bool(self.opt(f"{ACTION_PREFIX}{event_type}_skip_conditions"))
                call = ("automation", "trigger", data)
            self.hass.async_create_task(self._call(*call), eager_start=False)
            self.record("actions", f"Ran {target} for {event_type.replace('_', ' ')}")
            return
        script = self._scripts.get(event_type)
        if script is None:
            return
        context = Context()
        self.hass.async_create_task(
            script.async_run({"airscape": variables, **variables}, context),
            eager_start=False,
        )
        self.record("actions", f"Ran the {event_type.replace('_', ' ')} actions")

    def alert_mode(self, name: str) -> str:
        """off / once / repeat. Settings from before 2026.12.15 hold true / false."""
        key, can_repeat = ALERTS[name]
        value = self.opt(key)
        if value is True:
            return "once"
        if value in (False, None, ""):
            return "off"
        return "repeat" if value == "repeat" and can_repeat else ("off" if value == "off" else "once")

    def alert_targets(self, name: str) -> list[str]:
        """The alert's own targets, else the default targets."""
        return list(self.opt(f"notify_{name}_targets") or self.opt(CONF_NOTIFY_TARGETS) or [])

    def alert_repeat(self, name: str) -> tuple[float, int | None]:
        """(seconds between sends, most sends or None = until acknowledged), with the global defaults."""
        every = self.opt(f"notify_{name}_every") or self.opt(CONF_DEFAULT_EVERY) or 10
        stop = self.opt(f"notify_{name}_stop")
        if stop in (None, "", "default"):
            stop = self.opt(CONF_DEFAULT_STOP) or "max"
        most = None
        if stop != "ack":
            most = max(1, int(self.opt(f"notify_{name}_max") or self.opt(CONF_DEFAULT_MAX) or 1))
        return max(1.0, float(every)) * 60, most

    async def alert(self, name: str, title_key: str, message_key: str, **values: Any) -> None:
        """Send an alert, as its setting says. A repeating one comes back until it no longer applies,
        it was sent the most times, or someone taps Acknowledge."""
        mode = self.alert_mode(name)
        if mode == "off":
            return
        title, message = self.text(title_key, **values), self.text(message_key, **values)
        targets = self.alert_targets(name)
        if mode == "once":
            await self.async_notify(title, message, targets=targets)
            if name in CLEARED_ALERTS:  # remembered, so its "cleared" message can follow
                self._once[name] = {"title": title, "targets": targets, "cancel": None, "once": True}
            return
        await self.clear_alert(name, None, silent=True)
        every, most = self.alert_repeat(name)
        state = {"count": 0, "max": most, "title": title, "message": message, "cancel": None,
                 "targets": targets}
        self._repeats[name] = state
        self._listen_acks()

        async def send() -> None:
            if self._repeats.get(name) is not state:
                return
            state["count"] += 1
            await self.async_notify(title, message, data=self._alert_data(name), targets=targets)
            if most is not None and state["count"] >= most:
                self._repeats.pop(name, None)
                self.record("alert", f"{name}: sent {state['count']} time(s), the last one")
                return

            @callback
            def due(_now: datetime) -> None:
                state["cancel"] = None
                self.hass.async_create_task(send(), eager_start=False)

            state["cancel"] = async_call_later(self.hass, every, due)

        await send()

    def _alert_data(self, name: str) -> dict[str, Any]:
        return {
            "tag": f"airscape_{name}",
            "actions": [{"action": ACK_ACTION.format(name.upper()), "title": self.text("text_ack_button")}],
        }

    async def clear_alert(
        self, name: str, why: str | None, cleared: bool = False, silent: bool = False
    ) -> None:
        """Stop a repeating alert. cleared: also send its cleared message, when that's on."""
        state = self._repeats.pop(name, None) or self._once.pop(name, None)
        if state is None:
            return
        if state["cancel"]:
            state["cancel"]()
        if silent:
            return
        if not state.get("once"):
            await self.async_notify(
                None, "clear_notification", data={"tag": f"airscape_{name}"}, targets=state["targets"]
            )
        if why:
            self.record("alert", f"{name} alert cleared: {why}")
        if cleared and self.opt(f"notify_{name}_cleared"):
            await self.async_notify(
                state["title"], self.text(f"text_{name}_cleared"), targets=state["targets"]
            )

    @callback
    def _listen_acks(self) -> None:
        if self._ack_unsub is not None:
            return
        actions = {ACK_ACTION.format(n.upper()): n for n in ALERTS}

        @callback
        def tapped(event: Event) -> None:
            name = actions.get(event.data.get("action"))
            if name and name in self._repeats:
                self.hass.async_create_task(self.clear_alert(name, "Acknowledged"), eager_start=False)

        self._ack_unsub = self.hass.bus.async_listen("mobile_app_notification_action", tapped)

    async def async_notify(
        self,
        title: str | None,
        message: str,
        data: dict[str, Any] | None = None,
        targets: list[str] | None = None,
    ) -> None:
        for target in targets if targets is not None else (self.opt(CONF_NOTIFY_TARGETS) or []):
            service = target.removeprefix("notify.")
            if not self.hass.services.has_service("notify", service):
                self.record("error", f"Notify target {target} not found")
                continue
            payload: dict[str, Any] = {"message": message}
            if title:
                payload["title"] = title
            if data:
                payload["data"] = data
            await self._call("notify", service, payload)

    async def _call(self, domain: str, service: str, data: dict[str, Any]) -> None:
        try:
            await self.hass.services.async_call(domain, service, data, blocking=True)
        except Exception as err:  # noqa: BLE001 - one failed action must not stop the rest
            self.record("error", f"{domain}.{service} failed: {err}")

    # ------------------------------------------------------------------ diagnostics
    def snapshot(self) -> dict[str, Any]:
        return {
            "run_mode": self.run_mode,
            "presets": dict(self.presets),
            "safety": dict(self.safety),
            "program": self.program_text(),
            "next_wake": self.next_wake.isoformat() if self.next_wake else None,
            "repeating": {n: st["count"] for n, st in self._repeats.items()},
            "blocked_reason": self.blocked_reason,
            "indoor": self.indoor,
            "outdoor": self.outdoor,
            "windows": list(self.windows),
            "windows_open": self.windows_open,
            "cooling_available": self.cooling_available,
            "last_stop": self.last_stop,
            "log": list(self.log)[:20],
            **self.season_snapshot(),
        }


_SAFETY_NAMES = {SAFETY_WINDOWS: "Window stop", SAFETY_TOO_WARM: "Temperature stop"}


def _shade_list(items: Any, default_position: int) -> list[tuple[str, int]]:
    """[(entity_id, position)] from the options: dicts {entity, position} or plain entity IDs."""
    out: list[tuple[str, int]] = []
    for item in items or []:
        if isinstance(item, str):
            out.append((item, default_position))
        elif isinstance(item, dict) and item.get("entity"):
            position = item.get("position")
            out.append(
                (item["entity"], default_position if position in (None, "") else int(position))
            )
    return out


def _name(hass: HomeAssistant, entity_id: str) -> str:
    state = hass.states.get(entity_id)
    return state.name if state else entity_id
