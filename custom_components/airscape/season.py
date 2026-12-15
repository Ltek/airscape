"""Hibernate, seasons, hints and the watchdog (a part of the engine).

- **Watchdog**: when the fan has been offline for a while, an alert (on by default, also while hibernating unless
  switched off). It clears, with a "back online" message, when the fan answers again.
- **Hibernate**: the off-season. The run mode is Off and locked; Sleep, Wake, Manual Start, disarm, bypass, shades
  and cooling available stop; the fan is read less often; a fan that starts is turned off at once (on by default).
- **Seasons**: date windows that repeat every year. At their start and end, a reminder with buttons, or the switch
  flips on its own.
- **Hints**: a warm house and cool evenings while hibernating ("wake up?"), and a fan not used for weeks while
  awake ("hibernate?").
Small state (last run, evenings, reminders) is kept in .storage/airscape.<entry_id>.
"""

from __future__ import annotations

from datetime import date, datetime, timedelta
from typing import Any

from homeassistant.core import CALLBACK_TYPE, Event, callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.event import async_track_time_change
from homeassistant.helpers.storage import Store
from homeassistant.util import dt as dt_util

from .const import (
    BTN_HIBERNATE,
    BTN_LATER,
    BTN_NOT_YET,
    BTN_WAKE,
    CONF_HIBERNATE_SCAN,
    CONF_HIBERNATE_STOP_FAN,
    CONF_HIBERNATE_WATCHDOG,
    CONF_HINT,
    CONF_HINT_DAYS,
    CONF_HINT_FROM,
    CONF_HINT_INDOOR,
    CONF_HINT_OF,
    CONF_HINT_TO,
    CONF_IDLE,
    CONF_IDLE_DAYS,
    CONF_SCAN_INTERVAL,
    CONF_SEASON_END,
    CONF_SEASON_START,
    CONF_SEASON_TIME,
    CONF_SEASONS,
    CONF_WATCHDOG,
    CONF_WATCHDOG_DELAY,
    DOMAIN,
    RUN_MODE_OFF,
    SNOOZE_DAYS,
)

STORE_VERSION = 1
KEEP_EVENINGS = 30

# kind -> (alert, title text, message text, buttons)
REMINDERS: dict[str, tuple[str, str, str, tuple[str, str]]] = {
    "start": ("season", "text_season_start_title", "text_season_start", (BTN_WAKE, BTN_LATER)),
    "end": ("season", "text_season_end_title", "text_season_end", (BTN_HIBERNATE, BTN_NOT_YET)),
    "hint": ("season_hint", "text_season_hint_title", "text_season_hint", (BTN_WAKE, BTN_LATER)),
    "idle": ("idle_hint", "text_idle_hint_title", "text_idle_hint", (BTN_HIBERNATE, BTN_NOT_YET)),
}
BUTTON_TEXT = {
    BTN_WAKE: "text_btn_wake",
    BTN_LATER: "text_btn_later",
    BTN_HIBERNATE: "text_btn_hibernate",
    BTN_NOT_YET: "text_btn_not_yet",
}


def _hms(value: Any, default: str) -> tuple[int, int, int]:
    parts = (str(value or default).split(":") + ["0", "0"])[:3]
    return int(parts[0]), int(parts[1]), int(parts[2])


def _md(text: str, year: int) -> date | None:
    """MM-DD in a year; Feb 29 is Feb 28 in other years."""
    try:
        month, day = (int(x) for x in str(text).split("-")[:2])
    except ValueError:
        return None
    for d in (day, day - 1, day - 2, day - 3):
        try:
            return date(year, month, d)
        except ValueError:
            continue
    return None


def season_windows(seasons: list[dict[str, str]] | None, around: date) -> list[tuple[date, date]]:
    """Every (first day, last day) of the seasons near `around` (last, this and next year; across New Year too)."""
    out: list[tuple[date, date]] = []
    for item in seasons or []:
        for year in (around.year - 1, around.year, around.year + 1):
            start = _md(item.get("start", ""), year)
            end = _md(item.get("end", ""), year)
            if start is None or end is None:
                continue
            if end < start:  # e.g. Nov 15 – Feb 15
                end = _md(item.get("end", ""), year + 1) or end
            out.append((start, end))
    return sorted(out)


def in_season(seasons: list[dict[str, str]] | None, day: date) -> bool:
    return any(s <= day <= e for s, e in season_windows(seasons, day))


def next_change(seasons: list[dict[str, str]] | None, day: date) -> tuple[str, date] | None:
    """("start" | "end", the day it happens) next after `day`. The end happens the day after the last day."""
    events = []
    for s, e in season_windows(seasons, day):
        events.append(("start", s))
        events.append(("end", e + timedelta(days=1)))
    later = sorted((d, k) for k, d in events if d > day)
    return (later[0][1], later[0][0]) if later else None


class SeasonMixin:
    """Hibernate, seasons, hints and the watchdog. Mixed into AirscapeEngine."""

    # ------------------------------------------------------------------ set up
    def _season_init(self) -> None:
        from .engine import Hold  # noqa: PLC0415 - engine imports this module

        self.hibernating = False
        self.offline_since: datetime | None = None
        self._offline_alerted = False
        self._watch_hold = Hold(self.hass, 300, self._watchdog_fired)
        self._season_store: Store = Store(
            self.hass, STORE_VERSION, f"{DOMAIN}.{self.entry.entry_id}"
        )
        self._sdata: dict[str, Any] = {}
        self._season_unsubs: list[CALLBACK_TYPE] = []

    async def _season_start(self) -> None:
        self._sdata = await self._season_store.async_load() or {}
        if not self._sdata.get("last_run"):
            # No history yet: count from today, so the idle hint doesn't come at once.
            self._sdata["last_run"] = dt_util.now().date().isoformat()
            self._season_save()
        if self.hibernating and self.run_mode != RUN_MODE_OFF:
            self.run_mode = RUN_MODE_OFF  # hibernate locks it; nothing to run on the way
        self._season_unsubs.append(
            self.hass.bus.async_listen("mobile_app_notification_action", self._season_button)
        )

    def _season_watchers(self) -> None:
        """(Again) after the options change: the daily check, the watchdog delay, the poll interval."""
        h, m, s = _hms(self.opt(CONF_SEASON_TIME), "09:00:00")
        self._unsubs.append(
            async_track_time_change(self.hass, self._season_daily, hour=h, minute=m, second=s)
        )
        self._watch_hold.set_seconds(float(self.opt(CONF_WATCHDOG_DELAY) or 5) * 60)
        self._apply_interval()

    @callback
    def _season_stop(self) -> None:
        for unsub in self._season_unsubs:
            unsub()
        self._season_unsubs.clear()
        self._watch_hold.reset()

    def _season_save(self) -> None:
        self._season_store.async_delay_save(lambda: dict(self._sdata), 5)

    @callback
    def restore_hibernate(self, value: bool) -> None:
        self.hibernating = value

    def _apply_interval(self) -> None:
        key = CONF_HIBERNATE_SCAN if self.hibernating else CONF_SCAN_INTERVAL
        seconds = float(self.opt(key) or 60)
        if self.coordinator.update_interval != timedelta(seconds=seconds):
            self.coordinator.update_interval = timedelta(seconds=seconds)

    # ------------------------------------------------------------------ hibernate
    @property
    def hibernate_stops_fan(self) -> bool:
        return self.hibernating and bool(self.opt(CONF_HIBERNATE_STOP_FAN))

    async def async_set_hibernate(self, value: bool, reason: str) -> None:
        if value == self.hibernating:
            return
        self.hibernating = value
        self._sdata["hibernate_since"] = dt_util.utcnow().isoformat() if value else None
        self._sdata.pop("pending", None)
        self._season_save()
        self.record("season", f"{'Hibernating' if value else 'Woke up'} ({reason})")
        if value:
            self._cancel_program("Hibernating")
            if self.run_mode != RUN_MODE_OFF:
                await self.async_set_run_mode(RUN_MODE_OFF, "Hibernating")
            if self.hibernate_stops_fan and self.speed > 0:
                try:
                    await self.async_turn_off("Hibernating")
                except HomeAssistantError as err:
                    self.record("error", f"Could not turn the fan off: {err}")
            for name in ("cooling", "idle_hint"):
                await self.clear_alert(name, "Hibernating")
        else:
            await self.clear_alert("hibernate_stop", "Woke up")
        self._apply_interval()
        self._watchdog_update()
        self._changed()
        await self._fire("hibernate_on" if value else "hibernate_off", reason=reason)
        if not value:
            await self.coordinator.async_request_refresh()

    async def _hibernate_fan_started(self) -> bool:
        """The fan started while hibernating. True when it was turned off again (nothing else to do)."""
        if not self.hibernate_stops_fan:
            return False
        self.record("season", "The fan started while hibernating: turned it off")
        try:
            await self.async_turn_off("Hibernating")
        except HomeAssistantError as err:
            self.record("error", f"Could not turn the fan off: {err}")
        await self.alert("hibernate_stop", "text_hibernate_stop_title", "text_hibernate_stop")
        return True

    # ------------------------------------------------------------------ watchdog
    @property
    def watchdog_on(self) -> bool:
        if not self.opt(CONF_WATCHDOG):
            return False
        return not (self.hibernating and not self.opt(CONF_HIBERNATE_WATCHDOG))

    @callback
    def _watchdog_update(self) -> None:
        offline = not self.coordinator.last_update_success
        if offline and self.offline_since is None:
            self.offline_since = dt_util.utcnow()
            self.record("watchdog", "The fan stopped answering")
        elif not offline and self.offline_since is not None:
            self.offline_since = None
            self.record("watchdog", "The fan answers again")
            if self._offline_alerted:
                self._offline_alerted = False
                self.hass.async_create_task(self._back_online(), eager_start=False)
        self._watch_hold.update(offline and self.watchdog_on)
        self._changed()

    @callback
    def _watchdog_fired(self) -> None:
        self._offline_alerted = True
        self.hass.async_create_task(self._went_offline(), eager_start=False)

    async def _went_offline(self) -> None:
        minutes = int(round(float(self.opt(CONF_WATCHDOG_DELAY) or 5)))
        await self.alert("offline", "text_offline_title", "text_offline", minutes=minutes)
        await self._fire("fan_offline", reason=f"No answer for {minutes} min")

    async def _back_online(self) -> None:
        await self.clear_alert("offline", "Back online", cleared=True)
        await self._fire("fan_online")

    # ------------------------------------------------------------------ house, for the hint
    @callback
    def _season_track_house(self) -> None:
        if not self._started:
            return
        now = dt_util.now()
        today = now.date().isoformat()
        if self.speed > 0 and self._sdata.get("last_run") != today:
            self._sdata["last_run"] = today
            self._season_save()
        if not (self.opt(CONF_HINT) and self.cooling_available and self.indoor is not None):
            return
        if self.indoor < float(self.opt(CONF_HINT_INDOOR) or 0):
            return
        start = now.replace(hour=0, minute=0, second=0, microsecond=0)
        h1, m1, s1 = _hms(self.opt(CONF_HINT_FROM), "17:00:00")
        h2, m2, s2 = _hms(self.opt(CONF_HINT_TO), "23:59:00")
        if not (start.replace(hour=h1, minute=m1, second=s1) <= now <= start.replace(hour=h2, minute=m2, second=s2)):
            return
        evenings = self._sdata.setdefault("evenings", [])
        if today not in evenings:
            evenings.append(today)
            del evenings[:-KEEP_EVENINGS]
            self._season_save()

    # ------------------------------------------------------------------ the daily check
    @callback
    def _season_daily(self, _now: datetime) -> None:
        self.hass.async_create_task(self.async_season_check(), eager_start=False)

    async def async_season_check(self) -> None:
        today = dt_util.now().date()
        seasons = self.opt(CONF_SEASONS) or []
        windows = season_windows(seasons, today)
        starts = any(s == today for s, _ in windows)
        ends = any(e + timedelta(days=1) == today for _, e in windows)
        if starts and self.hibernating:
            await self._season_boundary("start")
        elif ends and not self.hibernating:
            await self._season_boundary("end")
        pending = self._sdata.get("pending")
        if pending and date.fromisoformat(pending["date"]) <= today:
            self._sdata.pop("pending", None)
            self._season_save()
            if (pending["kind"] == "start") == self.hibernating:
                await self.async_remind(pending["kind"])
        if self.hibernating:
            await self._maybe_hint(today)
        else:
            await self._maybe_idle(today)

    async def _season_boundary(self, kind: str) -> None:
        action = self.opt(CONF_SEASON_START if kind == "start" else CONF_SEASON_END)
        if action == "remind":
            await self.async_remind(kind)
        elif action == "auto":
            await self.async_set_hibernate(kind == "end", f"Season {'started' if kind == 'start' else 'ended'}")
            text = "text_season_auto_wake" if kind == "start" else "text_season_auto_hibernate"
            if self.alert_mode("season") != "off":
                await self.async_notify(
                    self.text("text_season_start_title" if kind == "start" else "text_season_end_title"),
                    self.text(text),
                    targets=self.alert_targets("season"),
                )

    def _recent(self, key: str, today: date) -> bool:
        last = self._sdata.get(key)
        return bool(last) and (today - date.fromisoformat(last)).days < SNOOZE_DAYS

    async def _maybe_hint(self, today: date) -> None:
        if not self.opt(CONF_HINT) or self._recent("last_hint", today):
            return
        of = int(self.opt(CONF_HINT_OF) or 5)
        need = int(self.opt(CONF_HINT_DAYS) or 3)
        since = today - timedelta(days=of)
        count = sum(1 for d in self._sdata.get("evenings", []) if since <= date.fromisoformat(d) < today)
        if count >= need:
            self._sdata["last_hint"] = today.isoformat()
            self._season_save()
            await self.async_remind("hint", days=count, of=of)

    async def _maybe_idle(self, today: date) -> None:
        if not self.opt(CONF_IDLE) or self._recent("last_idle", today):
            return
        if self.run_mode != RUN_MODE_OFF or self.speed > 0:
            return
        last = date.fromisoformat(self._sdata.get("last_run") or today.isoformat())
        days = (today - last).days
        if days >= int(self.opt(CONF_IDLE_DAYS) or 21):
            self._sdata["last_idle"] = today.isoformat()
            self._season_save()
            await self.async_remind("idle", days=days)

    # ------------------------------------------------------------------ reminders and their buttons
    async def async_remind(self, kind: str, **values: Any) -> None:
        alert, title_key, message_key, buttons = REMINDERS[kind]
        self.record("season", f"Reminder: {kind}")
        await self._fire("season_reminder", reason=kind)
        if self.alert_mode(alert) == "off":
            return
        await self.async_notify(
            self.text(title_key, **values),
            self.text(message_key, **values),
            data={
                "tag": f"airscape_season_{kind}",
                "actions": [
                    {"action": f"{b}_{kind.upper()}", "title": self.text(BUTTON_TEXT[b])}
                    for b in buttons
                ],
            },
            targets=self.alert_targets(alert),
        )

    @callback
    def _season_button(self, event: Event) -> None:
        action = str(event.data.get("action") or "")
        for button in (BTN_WAKE, BTN_LATER, BTN_HIBERNATE, BTN_NOT_YET):
            prefix = f"{button}_"
            if action.startswith(prefix) and action[len(prefix):].lower() in REMINDERS:
                kind = action[len(prefix):].lower()
                self.hass.async_create_task(self._season_answer(button, kind), eager_start=False)
                return

    async def _season_answer(self, button: str, kind: str) -> None:
        alert = REMINDERS[kind][0]
        await self.async_notify(
            None, "clear_notification", data={"tag": f"airscape_season_{kind}"},
            targets=self.alert_targets(alert),
        )
        if button == BTN_WAKE:
            await self.async_set_hibernate(False, "Woken up from a notification")
        elif button == BTN_HIBERNATE:
            await self.async_set_hibernate(True, "From a notification")
        elif kind in ("start", "end"):  # remind me in a week / not yet
            when = dt_util.now().date() + timedelta(days=SNOOZE_DAYS)
            self._sdata["pending"] = {"kind": kind, "date": when.isoformat()}
            self._season_save()
            self.record("season", f"Reminder again on {when.isoformat()}")

    # ------------------------------------------------------------------ for the page
    def season_snapshot(self) -> dict[str, Any]:
        today = dt_util.now().date()
        seasons = self.opt(CONF_SEASONS) or []
        nxt = next_change(seasons, today)
        of = int(self.opt(CONF_HINT_OF) or 5)
        since = today - timedelta(days=of)
        return {
            "hibernating": self.hibernating,
            "hibernate_since": self._sdata.get("hibernate_since"),
            "offline_since": self.offline_since.isoformat() if self.offline_since else None,
            "watchdog_on": self.watchdog_on,
            "in_season": in_season(seasons, today) if seasons else None,
            "next_change": {"kind": nxt[0], "date": nxt[1].isoformat()} if nxt else None,
            "pending": self._sdata.get("pending"),
            "last_run": self._sdata.get("last_run"),
            "warm_evenings": sum(
                1 for d in self._sdata.get("evenings", []) if since <= date.fromisoformat(d) < today
            ),
        }
