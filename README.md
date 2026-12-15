<h1 align="center">Airscape (Ltek)</h1>

<p align="center">
  <img src="custom_components/airscape/brand/icon@2x.png" alt="Airscape" width="128">
</p>

<p align="center">
  <strong>AirScape whole house fans in Home Assistant, with the run modes, safety stops and house steps built in</strong><br>
  Talks to the fan's Gen2 controls on your network, no cloud. Night programs, window and temperature safety stops,
  shades, alarm and bypass are settings in the integration, not automations you could delete by accident. NO YAML
  required.
</p>

<p align="center">
  <a href="https://my.home-assistant.io/redirect/hacs_repository/?owner=Ltek&repository=airscape&category=integration"><img src="https://my.home-assistant.io/badges/hacs_repository.svg" alt="Open your Home Assistant instance and open this repository in HACS."></a>
</p>

Using [quielb/hass-airscape](https://github.com/quielb/hass-airscape)? See
[Moving from quielb's Airscape](#-moving-from-quielbs-airscape).

---

### ✨ Highlights

- 🌀 **The fan** — on/off and speed, a speed number, timer, attic temperature, CFM, power and energy; every speed step is checked
- 🌙 **Run modes** — Off, Multi Speed, Constant and No Fan, kept across restarts, with speed presets
- ⏱️ **Sleep and Wake** — a night ramp (low, then medium, then high) started by your house mode, and a wind-down at a time, dawn or sunrise; any change cancels them
- 🪟 **Safety stops** — the fan stops when every window has closed, or when it is warmer outside than in; a start is refused when it isn't safe
- 🌡️ **Temperatures** — indoor and outdoor groups of any number of sensors, combined by average, highest, lowest, median or first available
- 🪟 **Shades** — the shades to open for airflow and to close afterwards, each with its position, or ask first
- 🔐 **Alarm and bypass** — disarm when the run mode is turned on (House Modes, an alarm panel or a script), and keep your bypass switches on
- 🔔 **Notifications** — safety stops, refused starts and bypass, with texts you set
- ⚙️ **Your actions and events** — for each event, actions you write, a script or an automation, and an `airscape_event` for automations
- 🔁 **Repeating alerts** — every notification can repeat, a number of times or until someone taps Acknowledge, and stops when it no longer applies; each has its own targets or the defaults
- 😴 **Hibernate and seasons** — the off-season: the run mode is locked Off and the fan kept off; season dates remind you (or switch on their own), and hints suggest waking up or hibernating
- 🐕 **Watchdog** — a notification when the fan stops answering, and when it's back
- 📋 **Activity** — the integration's own log, the last stop and its reason, and the program running now

---

## 📚 Table of Contents

- [Moving from quielb's Airscape](#-moving-from-quielbs-airscape)
- [Terms](#-terms) — the words used on every page
- [Features at a Glance](#features-at-a-glance)
- [Run modes and programs](#-run-modes-and-programs)
- [Safety stops and start checks](#-safety-stops-and-start-checks)
- [Shades, alarm and bypass](#-shades-alarm-and-bypass)
- [Entities](#-entities)
- [Settings](#-settings) — every page, every setting and its default
- [Actions & Events](#-actions--events) — for your automations
- [How it works](#how-it-works)
- [Installation](#installation) — HACS + manual
- [Documentation](#documentation)
- [Troubleshooting](#troubleshooting)
- [Development](#development)
- [License](#license)

---

## 🚚 Moving from quielb's Airscape

Airscape (Ltek) uses the same domain (`airscape`) and the same unique IDs, so your entity IDs and history carry over.

1. **Remove** *Airscape Whole House Fan* in HACS, and let HACS delete its integration entry. Home Assistant keeps
   each entity's settings for 30 days and restores them when the fan is added again: entity IDs, names, labels,
   areas, hidden or disabled.
2. **Install** Airscape (Ltek) (see [Installation](#installation)), restart, and add the fan with its IP address.
   The old entity IDs come back, and a `number.<fan>_fan_speed` you had is restored too.
3. **Bring your settings over:** on the Airscape page, Settings → **Export and import** takes a settings file
   (see [Settings](#-settings)), or set the tabs by hand. Point your automations and cards at the new run-mode and
   preset entities, then delete your old helpers.
4. **Move your automations in:** set the Run Mode, Actions and Notifications tabs, then turn off the
   automations that did the same.

---

## 📖 Terms

| Term | Meaning |
|---|---|
| **Run mode** | What the fan is set up to do: **Off**, **Multi Speed**, **Constant** or **No Fan** (windows open for air, no fan). |
| **Preset** | A speed the programs use: low, medium, high and constant. |
| **Program** | A sequence of speed steps run by the integration: the sleep program and the wake steps. |
| **Sleep program** | Starts when an entity (e.g. your house mode) has a state (Sleep) for a time (30 minutes). |
| **Wake** | At a set time, or at dawn or sunrise, winds a running fan down. |
| **Window stop / Temperature stop** | The integration turns the fan off: every window closed (a safety stop), or warmer outside than in (a temperature stop). |
| **Start check** | The integration refuses to start the fan: every window closed, or the alarm not in an allowed state. |
| **Indoor / Outdoor** | A temperature combined from the sensors you choose. |
| **Cooling available** | Outside is cooler than inside by your margin. |
| **Bypass switch** | An `input_boolean` or switch your alarm uses to skip window zones; kept on while the fan may run. |
| **Your actions** | Actions you write, a script or an automation, run on an event after the integration's own steps. |

---

## Features at a Glance

| Feature | Details |
|---------|---------|
| **Fan** | On/off and speed as a percentage or a number; turning on without a speed uses your minimum speed |
| **Speed changes** | One request at a time to the fan; each step checked; waits for the doors when starting |
| **Run mode and presets** | Kept across restarts; usable while the fan is offline |
| **Sleep program** | Started by any entity and state after a delay; Multi Speed steps you set; Constant only if the fan is off, or always |
| **Wake** | A time, dawn or sunrise (with minutes before or after); wake steps for Multi Speed, a speed for Constant; can start the fan or only slow it |
| **Never restarted** | A program stops on a run-mode change, a safety stop or the fan being turned off, and never starts the fan again |
| **Window stop** | Every window closed for N seconds; a label and/or a list; unavailable sensors skipped |
| **Temperature stop** | Outside warmer than inside by a margin for N minutes; can set the run mode Off |
| **Start checks** | Windows, and optionally an alarm panel's state |
| **After the fan stops** | Run mode Off after N seconds; shades closed, or a notification asks first |
| **Temperatures** | Groups of sensors; average, highest, lowest, median or first available; °C and °F converted |
| **Shades** | Open and close lists, each shade with its position; open always, only after sunset, or never |
| **Alarm** | Disarm through House Modes, an alarm panel (with code) or a script; skipped when already disarmed |
| **Bypass** | Switches kept on while the run mode isn't Off (or the fan runs), turned back on if something turns them off |
| **Notifications** | Targets you choose; each alert off, once or repeating; every string, with `{reason}`, `{run_mode}`, `{entity}`, `{speed}`, `{indoor}`, `{outdoor}` |
| **Your actions** | Per event: actions you write, a script, or an automation, with the event's values as variables |
| **Repeating alerts** | Every notification: off, once, or every N minutes up to M times or until acknowledged, ending when it no longer applies; its own targets or the defaults; a cleared message for stops, refused starts and cooling |
| **Activity** | The last 50 things it did; Last stop with its reason; the program and its next step |
| **Export and import** | Every setting and the presets in one YAML file; an import shows its changes before saving |
| **Hibernate** | The run mode locked Off, Sleep/Wake/shades/alarm/bypass/cooling off, the fan kept off (turned off at once if it starts), read less often; a switch entity |
| **Seasons** | Yearly date windows; at their start and end a reminder with buttons, or it switches on its own; weather and not-used hints |
| **Watchdog** | Fan offline after N minutes, and back online; a Fan online sensor |
| **Diagnostics** | One download with the fan's status and the integration's state; addresses and the alarm code removed |

---

## 🌙 Run modes and programs

| Run mode | What happens |
|---|---|
| **Off** | Nothing runs on its own. |
| **Multi Speed** | When the sleep program starts, the fan ramps through the steps (default: low, then medium 15 min later, then high 30 min after that). At the wake time it winds down (medium, then low 30 min later). |
| **Constant** | When the sleep program starts, the fan goes to the constant speed (only if it was off, by default). At the wake time it goes to the wake speed. |
| **No Fan** | Windows open for air, no fan: shades, alarm and bypass act as for the other modes; no speeds are set. |

Turning the run mode on (from Off) opens the airflow shades, runs the disarm step and turns the bypass switches on,
as set. Starting the fan while the run mode is Off sets the run mode to Constant, unless you choose otherwise.

A program stops as soon as the run mode changes, a safety stop happens or the fan is turned off, and it never starts
the fan again after that. The **Program** sensor shows what runs now, e.g. `Sleep: high at 23:45`.

---

## 🪟 Safety stops and start checks

A whole house fan pulls air in through open windows. Running it with the windows shut can pull air down the
chimney or a gas appliance's flue.

- **Windows** — when every window (a label and/or a list of sensors) has been closed for a few seconds, the fan stops.
  A sensor that is unavailable is skipped.
- **Temperature stop** — when outside has been warmer than inside (plus a margin) for a set time, the fan stops and, by
  default, the run mode goes Off.
- **Start checks** — a start from Home Assistant is refused when every window is closed, and optionally unless an
  alarm panel is in an allowed state. A start at the wall control with every window closed is stopped by the window
  stop.
- **After the fan stops** (30 s by default) — the run mode goes Off, and the shades close or you are asked first.

Each stop has a switch to turn it off (**Window stop**, **Temperature stop**). Every stop is recorded
in **Last stop** and **Activity**, and can send a notification.

---

## 🏠 Shades, alarm and bypass

| | What it does |
|---|---|
| **Open shades** | A list of shades, each with a position, opened when the run mode is turned on: always, only after sunset, or never. The **Open shades** button opens them any time. |
| **Close shades** | A list of shades, each with a position (0 = closed), after the fan stops: close them, ask first (a notification with a button) or leave them. The **Close shades** button closes them any time. |
| **Disarm** | When the run mode is turned on: nothing, House Modes (`house_modes.set_house_mode`, skipped when already in that mode), an alarm panel with its code, or a script. |
| **Bypass** | Switches kept on while the run mode isn't Off, and others while the fan runs too. Turned back on if something turns them off; never turned off by the integration. |

---

## 🧩 Entities

| Entity | What it is |
|---|---|
| **Fan** | On/off and speed (as a percentage). |
| **Fan speed** | The speed as a number, 0 (off) to the model's highest. |
| **Run mode** | Off / Multi Speed / Constant / No Fan. |
| **Low / Medium / High / Constant speed** | The presets. |
| **Attic temperature, CFM, Power usage, Timer** | From the fan. |
| **Timer ends** | When the shut-off timer runs out. |
| **Energy** | kWh, added up from the power reading; for the Energy dashboard. |
| **Indoor / Outdoor temperature** | Combined from your sensors; the sensors used are an attribute. |
| **Cooling available** | On when outside is cooler than inside by your margin. |
| **Windows open** | On when any of your windows is open. |
| **Program** | What runs now and its next step. |
| **Last stop** | Why the fan last stopped: at the fan, in Home Assistant, timer, windows closed, too warm. |
| **Activity** | The newest line of the integration's log; the last 20 in the `log` attribute. |
| **Window stop / Temperature stop** | Turn each stop on or off. |
| **Add time** | Adds an hour to the shut-off timer (the fan must be running). |
| **Open shades / Close shades** | Act on the shade lists. |
| **Inside / Outside temperature, Door moving, Interlock 1 / 2, Setpoint** | From the fan; off by default. |

The run mode, presets, switches and house values keep working while the fan can't be reached.

---

## 🛠️ Settings

Everything is set up on one admin page: **Airscape** in the sidebar, or Settings → Devices & services →
Airscape (Ltek) → **Configure**. Admins only. Change what you need on a tab and press **Save**; a setting applies at
once, and a program that is running carries on. On the setting tabs every section folds (all start folded, with a
summary); *Expand all* opens a whole tab. To change the fan's address, use **Reconfigure** on the integration.

| Tab | What's on it |
|---|---|
| **Overview** | Status and controls only (a banner while hibernating or offline, with Wake up): the fan, run mode, speed, Open / Close shades, Add an hour, the house temperatures and windows, and the History Log (folded) |
| **Run Mode** | Set once, rarely changed; the parts fold. **Modes**: the speed presets (they apply at once), Sleep, Wake (a time, dawn or sunrise), Manual Start. **Temperatures**: the indoor and outdoor sensors, Cooling available and its actions |
| **Actions** | **Starting**: start checks, open shades, disarm, bypass switches, and the actions for run mode turned on, fan started and start refused. **Stopping**: the window stop (with the windows it watches, open or closed) and the temperature stop, each with its on/off switch, after the fan stops, close shades, and the actions for a stop, fan stopped and run mode turned off. Each step folds |
| **Seasons** | Everything about the off-season: **Hibernate** (keep the fan off, how often to read it, the watchdog while hibernating), **Season dates** and what happens at their start and end, **Hints** (weather, not used for a while), their **Notifications** and **Your actions** |
| **Notifications** | Global Defaults (default targets, how often to repeat, the most times or until acknowledged); then panels for Fan, Run Mode, Shades, Bypass, Temperature and Windows (the season notifications are on the Seasons tab), each notification (off, once or repeating) with its own targets and repeat settings, or the defaults, and its Notification Strings |
| **Settings** | The fan's connection, the watchdog, the sidebar, and **export and import** of every setting |

Each event's **Your actions** runs one of: actions you write (YAML, as in a script), a script you pick, or an
automation you pick (optionally skipping its conditions). A script or automation gets the event's values as
variables (`type`, `run_mode`, `previous`, `reason`, `speed`, `indoor`, `outdoor`).

<details>
<summary><strong>All settings with their defaults</strong></summary>

Every setting by its name in an exported file, with its default (— = empty or off). A file you import only needs the settings it changes.

**Seasons tab**

| Setting | Default |
|---|---|
| `hibernate_stop_fan` | true |
| `hibernate_scan_interval` | 60 |
| `hibernate_watchdog` | true |
| `seasons` | — |
| `season_start_action` | remind |
| `season_end_action` | auto |
| `season_time` | 09:00:00 |
| `hint_enabled` | true |
| `hint_days` | 3 |
| `hint_of` | 5 |
| `hint_indoor_min` | 74.0 |
| `hint_from` | 17:00:00 |
| `hint_to` | 23:59:00 |
| `idle_enabled` | true |
| `idle_days` | 21 |

`seasons` is a list of `start` / `end` as MM-DD (the end is the last day). The start and end actions are `remind`, `auto` or `none`. Hibernating itself is the Hibernate switch entity, not a setting.

**Run Mode: Modes and Temperatures**

| Setting | Default |
|---|---|
| `program_entity` | — |
| `program_state` | — |
| `program_delay` | 30 |
| `program_if_already` | false |
| `multi_steps` | speed: low, after: 0; speed: medium, after: 15; speed: high, after: 30 |
| `constant_only_if_off` | true |
| `wake_when` | time |
| `wake_time` | — |
| `wake_offset` | 0 |
| `wake_multi_steps` | speed: medium, after: 0; speed: low, after: 30 |
| `wake_constant` | low |
| `wake_only_if_running` | true |
| `manual_start` | constant |
| `indoor_sensors` | — |
| `indoor_rule` | average |
| `outdoor_sensors` | — |
| `outdoor_rule` | average |
| `cooling_margin` | 2.0 |
| `cooling_max_outdoor` | — |

**Actions: Starting**

| Setting | Default |
|---|---|
| `guard_windows` | true |
| `guard_alarm_entity` | — |
| `guard_alarm_states` | disarmed |
| `open_shades` | — |
| `open_when` | always |
| `disarm_method` | none |
| `disarm_mode` | Disarmed |
| `disarm_skip_entity` | — |
| `alarm_panel` | — |
| `alarm_code` | — |
| `disarm_script` | — |
| `bypass_run_mode` | — |
| `bypass_fan` | — |

**Actions: Stopping**

| Setting | Default |
|---|---|
| `windows_label` | — |
| `windows_entities` | — |
| `windows_delay` | 3 |
| `windows_run_mode_off` | false |
| `too_warm_margin` | 0.0 |
| `too_warm_delay` | 5 |
| `too_warm_run_mode_off` | true |
| `fan_stop_delay` | 30 |
| `fan_stop_run_mode_off` | true |
| `close_shades` | — |
| `close_when` | ask |
| `ask_timeout` | 5 |

**Notifications: Global Defaults**

| Setting | Default |
|---|---|
| `notify_targets` | — |
| `notify_default_every` | 10 |
| `notify_default_max` | 6 |
| `notify_default_stop` | max |
| `text_ack_button` | Acknowledge |

**Notifications: each alert**

| Setting | Default |
|---|---|
| `notify_safety` | once |
| `notify_too_warm` | once |
| `notify_blocked` | once |
| `notify_cooling` | off |
| `notify_bypass` | once |
| `notify_bypass_fan` | once |
| `notify_fan_started` | off |
| `notify_fan_stopped` | off |
| `notify_run_mode_on` | off |
| `notify_run_mode_off` | off |
| `notify_offline` | repeat |
| `notify_hibernate_stop` | once |
| `notify_season` | once |
| `notify_season_hint` | once |
| `notify_idle_hint` | once |

Each is `off`, `once` or `repeat` (`season`, `season_hint` and `idle_hint`: off or once; `true` / `false` from older files mean once / off). Per alert, empty = the Global Defaults:

| Setting | Default |
|---|---|
| `notify_<alert>_targets` | — |
| `notify_<alert>_every` | — (minutes) |
| `notify_<alert>_stop` | default (`default`, `max` or `ack` = until acknowledged) |
| `notify_<alert>_max` | — |
| `notify_<alert>_cleared` | false, true for `offline` (only `safety`, `too_warm`, `blocked`, `cooling`, `offline`) |
| `notify_ask_targets` | — (the close-shades question) |

Alerts: `safety` (window stop), `too_warm` (temperature stop; uses `safety`'s settings until set), `blocked`, `cooling`, `bypass`, `bypass_fan`, `fan_started`, `fan_stopped`, `run_mode_on`, `run_mode_off`, `offline`, `hibernate_stop`, `season`, `season_hint`, `idle_hint`. Their strings are `text_<alert>_title`, `text_<alert>` and, for the cleared ones, `text_<alert>_cleared`; the season reminders use `text_season_start…`, `text_season_end…`, `text_season_auto_…` and `text_btn_…`.

**Settings**

| Setting | Default |
|---|---|
| `minimum_speed` | 1 |
| `scan_interval` | 5 |
| `max_speed` | 0 |
| `door_timeout` | 90 |
| `failures_before_unavailable` | 3 |
| `watchdog` | true |
| `watchdog_delay` | 5 |
| `sidebar` | true |

**Your actions (Actions, Run Mode and Seasons tabs)**

| Setting | Default |
|---|---|
| `actions_<event>_how` | yaml (`yaml`, `script` or `automation`) |
| `actions_<event>` | — (the actions, when how is yaml) |
| `actions_<event>_script` | — |
| `actions_<event>_automation` | — |
| `actions_<event>_skip_conditions` | false |

Events: `hibernate_on`, `hibernate_off`, `fan_offline`, `fan_online`, `run_mode_on`, `run_mode_off`, `fan_started`, `fan_stopped`, `safety_stop`, `cooling_available`, `start_blocked`.

</details>

---

## ⚙️ Actions & Events

**Actions**

| Action | What it does |
|---|---|
| `airscape.speed_up` | One speed faster; starts the fan at its minimum speed when it is off |
| `airscape.slow_down` | One speed slower, never below the minimum speed |
| `airscape.turn_on_to_minimum` | Turns the fan on (or changes it) to the minimum speed |

**Events** (for automation triggers)

| Event | Fired when |
|---|---|
| `airscape_event` | Something happened. `type`: `hibernate_on`, `hibernate_off`, `fan_offline`, `fan_online`, `season_reminder`, `run_mode_on`, `run_mode_off`, `fan_started`, `fan_stopped`, `safety_stop`, `cooling_available`, `start_blocked`; with `run_mode`, `previous`, `reason`, `speed`, `indoor`, `outdoor` |

```yaml
triggers:
  - trigger: event
    event_type: airscape_event
    event_data:
      type: safety_stop
```

The same values are variables in each event's **Your actions** (Actions, Run Mode and Seasons tabs).

---

## How it works

The fan's Gen2 controller has a small web server (`/fanspd.cgi`). It answers one request at a time and closes the
connection after every answer, so every request goes through one queue: a poll never interrupts a speed change. A
speed change presses up or down one step at a time and reads the result after each press; from off, it waits for the
doors to open, as the fan reports speed 0 until then. One missed poll doesn't make the entities unavailable; three
in a row do.

The run modes, programs, safety stops, shades, alarm and bypass run inside the integration. They watch the fan
and the entities you chose, so a long notification wait in an automation can never hold up a safety stop.

---

## Installation

### Install via HACS

[![Open your Home Assistant instance and open this repository in HACS.](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=Ltek&repository=airscape&category=integration)

1. Click the button above, **or** open **HACS → ⋮ → Custom repositories** and add
   `https://github.com/Ltek/airscape` as type **Integration**
2. Find **Airscape (Ltek)** and click **Download**
3. **Restart** Home Assistant
4. **Settings → Devices & services → Add integration → Airscape (Ltek)**, and enter the fan's IP address
5. Open **Airscape** in the sidebar and set the tabs you need (see [Settings](#-settings))

Requires Home Assistant 2026.3 or newer.

### Manual

Copy `custom_components/airscape` from this repository to `/config/custom_components/airscape` and restart Home
Assistant.

---

## Documentation

| Document | What's in it |
|---|---|
| [CHANGELOG.md](CHANGELOG.md) | Every build |

---

## Troubleshooting

**The fan shows as unavailable, or flips between available and unavailable**
- The fan answers one request at a time and can be slow. On **Fan settings**, raise the poll interval (30 s or
  more) or the failed polls before unavailable.

**The fan won't start from Home Assistant**
- A start check refused it: **Activity** and the start-refused notification give the reason (every window closed,
  or the alarm's state). Open a window, or change the start checks on the **Safety** page.

**The fan stopped on its own**
- **Last stop** says why: at the fan, timer, windows closed, too warm. **Activity** lists the steps around it.

**The night program didn't run**
- The run mode must be Multi Speed or Constant when the program's entity reaches its state, and stay so for the
  delay. **Activity** says when a program started, was cancelled and why, or didn't start after a safety stop.

**A speed change stops part way**
- The fan stopped answering the presses. The action gives an error with the speed it reached; the fan's state is
  read again right away.

**Send diagnostics** — the integration's ⋮ menu → **Download diagnostics** gives one file with the settings, the fan's
status and the integration's state, without addresses or the alarm code: attach it to an issue.

Report problems at [Ltek/airscape issues](https://github.com/Ltek/airscape/issues).

---

## Development

- Tests: `pytest -q` (tests in `tests/`; `tests/fakefan.py` is a fake fan controller).
- Build a release: write the `## v<version>` CHANGELOG entry (`YYYY.MM.DD.BUILD`), set the same version in
  `manifest.json` and `const.py`, run the tests, commit and tag `<version>`.

---

## License

MIT — see [LICENSE](LICENSE). Based on [hass-airscape](https://github.com/quielb/hass-airscape) by Barry Quiel (MIT),
modified extensively. A huge thank you to Barry.

---

<a href="https://github.com/Ltek/airscape"><img src="https://img.shields.io/badge/⭐_Star_on_GitHub-orange?style=for-the-badge" alt="Star on GitHub"></a>
<a href="https://github.com/Ltek/airscape/issues"><img src="https://img.shields.io/badge/🐛_Report_an_issue-white?style=for-the-badge" alt="Report an issue"></a>
