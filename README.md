# Airscape (Ltek)

A Home Assistant integration for [AirScape](https://airscapefans.com/) whole house fans with Gen2 controls.
It talks to the fan on your network; no cloud.

Based on [quielb/hass-airscape](https://github.com/quielb/hass-airscape) by Barry Quiel (MIT). It keeps the
same domain (`airscape`) and the same unique IDs, so it replaces that integration in place: your existing
entities, entity IDs and history stay.

[![Open your Home Assistant instance and open this repository in HACS.](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=Ltek&repository=airscape&category=integration)

## Install

1. In HACS, open the menu → **Custom repositories**, add `https://github.com/Ltek/airscape`, type **Integration**.
2. If you have quielb's **Airscape Whole House Fan** installed through HACS, remove it in HACS first
   (don't delete the integration under Settings → Devices & services: the config entry is kept and
   reused).
3. Download **Airscape (Ltek)** and restart Home Assistant.
4. New install: Settings → Devices & services → **Add integration** → **Airscape (Ltek)**, and enter the
   fan's IP address.

## Entities

| Entity | What it is |
|---|---|
| Fan | On/off and speed (as a percentage). Turning it on without a speed uses the **minimum speed**. |
| Fan speed | The speed as a number, 0 (off) to the model's highest. |
| Run mode | Off / Multi Speed / Constant / No Fan. Kept across restarts. |
| Low / Medium / High / Constant speed | Speed presets for the run modes (settings). Kept across restarts. |
| Attic temperature, CFM, Power usage, Timer | From the fan. |
| Timer ends | When the shut-off timer runs out. |
| Energy | kWh, added up from the power reading; works with the Energy dashboard. |
| Add time | Adds an hour to the shut-off timer (the fan must be running). |
| Inside / Outside temperature, Door moving, Interlock 1 / 2, Setpoint | Off by default; turn them on if your fan has them. |

The run mode and the presets work even while the fan can't be reached.

## Actions

| Action | What it does |
|---|---|
| `airscape.speed_up` | One speed faster; starts the fan at its minimum speed when it is off. |
| `airscape.slow_down` | One speed slower, never below the minimum speed. |
| `airscape.turn_on_to_minimum` | Turns the fan on (or changes it) to the minimum speed. |

## Settings

Settings → Devices & services → Airscape (Ltek) → **Configure**:

- **Settings**: minimum speed, poll interval (5 s by default; use 30 s or more if your fan is slow to answer),
  and the highest speed (0 = from the model).
- **Copy values from other entities**: copies the current value of entities you pick (for example the
  `input_select` and `input_number` helpers you used before) into the run mode and the presets, once.

To change the fan's address, use **Reconfigure** on the integration.

## How it talks to the fan

The fan answers one request at a time and closes the connection after every answer. All requests go
through one queue, so a poll never interrupts a speed change. A speed change presses up or down one step
at a time and checks the result after each press; starting from off, it waits for the doors to open. One
missed poll doesn't make the entities unavailable; three in a row do.

## History

See [CHANGELOG.md](CHANGELOG.md).
