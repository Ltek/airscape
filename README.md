# Airscape (Ltek)

A Home Assistant integration for [AirScape](https://airscapefans.com/) whole house fans with Gen2 controls.
It talks to the fan on your network, with no cloud. It also runs the fan's programs, safety stops,
shades, and alarm steps, so they don't depend on automations.

Based on [quielb/hass-airscape](https://github.com/quielb/hass-airscape) by Barry Quiel (MIT). It keeps the
same domain (`airscape`) and the same unique IDs, so it replaces that integration in place: your existing
entities, entity IDs and history stay.

[![Open your Home Assistant instance and open this repository in HACS.](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=Ltek&repository=airscape&category=integration)

## Install

1. In HACS, open the menu → **Custom repositories**, add `https://github.com/Ltek/airscape`, type **Integration**.
2. If you have quielb's **Airscape Whole House Fan** installed through HACS, remove it in HACS first.
   Don't delete the integration under Settings → Devices & services: the config entry is kept and
   reused.
3. Download **Airscape (Ltek)** and restart Home Assistant.
4. New install: Settings → Devices & services → **Add integration** → **Airscape (Ltek)**, and enter the
   fan's IP address.

## Run modes

| Run mode | What happens |
|---|---|
| Off | Nothing runs on its own. |
| Multi Speed | When the program starts (e.g. 30 minutes after the house goes to Sleep), the fan ramps through the steps (default: low, then medium 15 min later, then high 30 min after that). At the wake time a running fan winds down (medium, then low). |
| Constant | When the program starts, the fan goes to the constant speed (only if it was off, by default). At the wake time it drops to the wake speed. |
| No Fan | Windows open, no fan: shades, alarm and bypass act as for the other modes; no speeds are set. |

Turning the run mode on (from Off) opens the airflow shades, runs the disarm step, and turns the
bypass switches on, if you set them up. Starting the fan while the run mode is Off sets it to
Constant, unless you choose otherwise.

A program stops as soon as the run mode changes, a safety stop happens, or the fan is turned off.
It never restarts the fan after any of these.

## Safety stops and start checks

The fan pulls air in through open windows.

- **Windows**: when every window (a label, or a list of sensors) has been closed for a few seconds,
  the fan stops. A window sensor that is unavailable is skipped.
- **Too warm**: when the outdoor temperature has been above the indoor one (plus a margin) for a set
  time, the fan stops and, by default, the run mode goes Off.
- **Start check**: a start from Home Assistant is refused when every window is closed. Optionally it is
  also refused unless an alarm panel is in an allowed state. A start at the wall control while every
  window is closed is stopped by the window stop.
- **After the fan stops** (30 s by default): the run mode goes Off, and the shades close, or you are
  asked first.

Each stop has a switch entity to turn it off. Every stop is recorded in *Last stop* and the
*Activity* log, and can send a notification.

## Entities

| Entity | What it is |
|---|---|
| Fan | On/off and speed (as a percentage). Turning it on without a speed uses the **minimum speed**. |
| Fan speed | The speed as a number, 0 (off) to the model's highest. |
| Run mode | Off / Multi Speed / Constant / No Fan. Kept across restarts. |
| Low / Medium / High / Constant speed | Speed presets for the programs (settings). Kept across restarts. |
| Attic temperature, CFM, Power usage, Timer | From the fan. |
| Timer ends | When the shut-off timer runs out. |
| Energy | kWh, added up from the power reading; works with the Energy dashboard. |
| Indoor / Outdoor temperature | Combined from the sensors you pick (average, highest, lowest, median, or first available). |
| Cooling available | On when outside is cooler than inside by your margin (optionally also below a temperature). |
| Windows open | On when any of your windows is open. |
| Program | What runs now, e.g. "Sleep: high at 23:45". |
| Last stop | Why the fan last stopped: at the fan, in Home Assistant, timer, windows closed, too warm. |
| Activity | The integration's own log (newest line; the last 20 in the `log` attribute). |
| Stop when windows close / Stop when too warm | Turn each safety stop on or off. |
| Add time | Adds an hour to the shut-off timer (the fan must be running). |
| Open shades / Close shades | Act on the shade lists. |
| Inside / Outside temperature, Door moving, Interlock 1 / 2, Setpoint | From the fan; off by default. |

The run mode, presets, switches and house values keep working while the fan can't be reached.

## Settings

Settings → Devices & services → Airscape (Ltek) → **Configure**:

| Page | What it sets |
|---|---|
| Fan settings | Minimum speed, poll interval (5 s by default; use 30 s or more if your fan is slow to answer), highest speed |
| Temperatures | Indoor and outdoor sensors and how to combine each; when cooling is available |
| Programs | What starts the sleep program and after how long; the Multi Speed and wake steps; what a start while Off does |
| Safety stops and start checks | Windows, delays, too warm, what happens after the fan stops, the start checks |
| Shades | Shades to open (each with a position) and when; shades to close after the fan stops, or ask first |
| Alarm and bypass | Disarm when the run mode is turned on: nothing, House Modes, an alarm panel (with code), or a script. Bypass switches to keep on |
| Notifications | Where notifications go and which ones are sent |
| Extra actions | Your own actions for each event (see below) |
| Copy values from other entities | Copies the current value of entities you pick (e.g. old `input_select` / `input_number` helpers) into the run mode and presets, once |

To change the fan's address, use **Reconfigure** on the integration.

### All settings

In a notification text, `{reason}`, `{run_mode}` and `{entity}` are filled in.

Every setting, by page, with its default. A field left empty is off or unused.

**Fan settings**

| Setting | Default |
|---|---|
| Minimum speed | 1 |
| Poll interval | 5 s |
| Highest speed | 0 (from the model) |
| Wait for the doors to open for at most | 90 s |
| Unavailable after this many failed polls in a row | 3 |

**Temperatures**

| Setting | Default |
|---|---|
| Indoor sensors | — |
| Indoor: combine by | Average |
| Outdoor sensors | — |
| Outdoor: combine by | Average |
| Cooling available: outside cooler by at least | 2.0 |
| Cooling available: outside at or below | — |

**Programs (Multi Speed, Constant, Wake)**

| Setting | Default |
|---|---|
| Start when this entity… | — |
| …has this state | — |
| …for | 30 min |
| Also start when the run mode is turned on while that state already holds | off |
| Multi Speed steps | Low speed +0 min · Medium speed +15 min · High speed +30 min |
| Constant: only set the speed if the fan is off | on |
| Wake time | — |
| Wake steps (Multi Speed) | Medium speed +0 min · Low speed +30 min |
| Wake speed (Constant) | Low speed |
| When the fan is started while the run mode is Off | Set the run mode to Constant |
| Wake: only wind down a fan that is running | on |

**Safety stops and start checks**

| Setting | Default |
|---|---|
| Windows (label) | — |
| Windows (entities) | — |
| Stop when every window has been closed for | 3 s |
| Windows: also set the run mode to Off right away | off |
| Too warm: outside warmer than inside by more than | 0.0 |
| Too warm: for | 5 min |
| Too warm: also set the run mode to Off | on |
| When the fan has been off for | 30 s |
| …set the run mode to Off | on |
| Refuse to start the fan when every window is closed | on |
| Refuse to start unless this alarm panel… | — |
| …is in one of these states | Disarmed |

**Shades**

| Setting | Default |
|---|---|
| Shades to open (and position) | — |
| Open them when the run mode is turned on | Always |
| Shades to close (and position) | — |
| After the fan stops | Ask first |
| Wait for an answer for | 5 min |

**Alarm and bypass**

| Setting | Default |
|---|---|
| When the run mode is turned on, disarm with | Nothing |
| House mode to set | Disarmed |
| Skip if this entity already has that state | — |
| Alarm panel | — |
| Alarm code | — |
| Script | — |
| Keep on while the run mode isn't Off | — |
| Keep on while the run mode isn't Off or the fan runs | — |

**Notifications**

| Setting | Default |
|---|---|
| Send notifications to | — |
| Notify on a safety stop | on |
| Notify when a bypass switch is turned on or restored | on |
| Notify when a start is refused | on |
| Safety stop: title | Airscape turned off |
| Safety stop: message | Reason: {reason} |
| Start refused: title | Airscape start blocked |
| Start refused: message | {reason} |
| Bypass turned on: title | Airscape - bypass on |
| Bypass turned on: message | {entity} turned on - run mode {run_mode} |
| Bypass restored: title | Airscape - bypass restored |
| Bypass restored: message | {entity} was turned off while run mode is {run_mode}. Turned back on. |
| Close shades question: title | Airscape off - close the shades? |
| Close shades question: message | The fan has stopped ({reason}). |
| Close shades question: button | Close shades |

**Extra actions**

| Setting | Default |
|---|---|
| Run mode turned on | none |
| Run mode turned off | none |
| Fan started | none |
| Fan stopped (after the delay) | none |
| Safety stop | none |
| Cooling available | none |
| Start refused | none |

## Events and extra actions

Each of these is fired as an `airscape_event` event, and can run the actions you set on the
*Extra actions* page: `run_mode_on`, `run_mode_off`, `fan_started`, `fan_stopped`, `safety_stop`,
`cooling_available`, `start_blocked`.

The event data and the action variables are `type`, `run_mode`, `previous`, `reason`, `speed`,
`indoor`, `outdoor`.

```yaml
triggers:
  - trigger: event
    event_type: airscape_event
    event_data:
      type: safety_stop
```

## Actions

| Action | What it does |
|---|---|
| `airscape.speed_up` | One speed faster; starts the fan at its minimum speed when it is off. |
| `airscape.slow_down` | One speed slower, never below the minimum speed. |
| `airscape.turn_on_to_minimum` | Turns the fan on (or changes it) to the minimum speed. |

## How it talks to the fan

The fan answers one request at a time and closes the connection after every answer. All requests go
through one queue, so a poll never interrupts a speed change. A speed change presses up or down one
step at a time and checks the result after each press. Starting from off, it waits for the doors to
open. One missed poll doesn't make the entities unavailable; three in a row do.

## History

See [CHANGELOG.md](CHANGELOG.md).
