# Changelog

## v2026.12.15.9

- **Watchdog**: when the fan hasn't answered for 5 minutes (a setting), a **Fan offline** notification (repeats by
  default) and a **Fan back online** message when it answers again. On by default (Settings tab). New **Fan online**
  sensor, and *fan offline* / *fan back online* events with their own actions (Actions → Watchdog).
- A **Seasons** tab holds everything about the off-season: Hibernate, the season dates, the hints, their
  notifications and their actions. The Notifications tab points to it.
- **Hibernate** for the off-season: a **Hibernate** switch entity, a banner on the Overview with **Wake up**, and the
  Hibernate panel on the Seasons tab. While hibernating:
  - the run mode is Off and locked, and Sleep, Wake, Manual Start, disarm, bypass, shades and cooling available stop;
  - **the fan is kept off** (on by default): if it starts, at the wall or anywhere, it's turned off at once, open
    windows or not, with a notification; starts from Home Assistant are refused;
  - the fan is read every 60 seconds (a setting);
  - the watchdog stays on, unless you switch it off for hibernating.
- **Seasons**: date windows that repeat every year (e.g. Jun 1 – Jun 30, Aug 15 – Sep 20; over New Year too). When
  one starts or ends: a reminder with buttons (*Wake up* / *Remind me in a week*, *Hibernate now* / *Not yet*), or it
  switches on its own and tells you, or nothing. By default: remind at the start, switch on its own at the end.
- **Weather hint** while hibernating: cool evenings and a warm house (indoor 74° or more) on 3 of the last 5 days →
  "wake Airscape up?". **Not used for a while** while awake: no run in 21 days → "hibernate?". Each at most once a
  week; all the numbers are settings.
- New notifications on the Seasons tab (reminders, the weather hint, not used for a while, the fan started while
  hibernating) and under Notifications → **Fan** (fan offline). *Hibernate on* / *off* events with their own actions
  (Seasons tab).
- A notification sent **once** now also gets its **cleared** message (it used to need Repeat).

## v2026.12.15.8

- **Actions** tab (was Starting and Stopping): a **Starting** and a **Stopping** panel, always shown, each step and
  event a flat row that folds, as on Run Mode. Old links to Starting or Stopping open it.
- **Notifications** in panels: Global Defaults, **Fan** (started, stopped, start refused), **Run Mode** (on, off),
  **Shades** (the close-shades question), **Bypass**, **Temperature** (temperature stop, cooling available) and
  **Windows** (window stop).
- The **temperature stop has its own notification** now, separate from the window stop's. Until you set it, it uses
  what the window stop's is set to (as before, when both were one).
- Folding parts follow the design guide (CARD_DESIGN_SYSTEM.md §2): their titles in the accent colour, upper case,
  0.04em letter spacing; open = a 1px theme-accent border, no fill; group subtitles (Your actions, Notification
  Strings) in the theme accent, mixed case, semibold. The design tokens are on the page.

## v2026.12.15.7

- **Window stop** shows the windows it watches (the label's and the chosen ones) and whether each is open, closed or
  unavailable.
- **Run Mode**: the Modes and Temperatures panels always show; their parts (Speed presets, Sleep, Wake, Manual
  Start, Indoor, Outdoor, Cooling available) are flat rows that fold, all folded to begin with, each with a summary.
- **Notifications**:
  - **Global Defaults** (was Targets): the default targets, how often to repeat, and whether to stop after a number
    of times or keep going **until acknowledged**.
  - **Every notification can repeat** now (bypass, fan started / stopped, run mode on / off too), and each can have
    **its own targets**, its own repeat time and its own limit, or use the defaults. The close-shades question can
    have its own targets.
  - A repeating notification stops when it no longer applies: the fan starts or stops, the run mode is turned on or
    off, as fits each one.

## v2026.12.15.6

- **Run Mode** has two panels: **Modes** (speed presets, Sleep, Wake, Manual Start) and **Temperatures** (indoor,
  outdoor, cooling available and its actions).
- The stop switches moved to **Stopping**, each in its own stop's panel. The too-warm stop is now the
  **Temperature stop**: it isn't about safety, it keeps warm air out. Its switch entity is named *Temperature stop*,
  the window one *Window stop* (existing entity IDs don't change).
- The "Safety stop" event and alert are labelled **Window or temperature stop** (their keys are unchanged).

## v2026.12.15.5

The Airscape page, reorganized.

- **Tabs**: Overview · Run Mode · Starting · Stopping · Notifications · Settings.
  - **Overview** is status and controls only; the speed presets and safety-stop switches moved to Run Mode.
  - **Run Mode** holds what is set once: speed presets, safety-stop switches, Sleep, Wake, Manual Start (was
    "Starting by hand"), the indoor and outdoor temperatures and Cooling available.
  - **Starting** and **Stopping** replace Safety, Shades and Alarm & Bypass, and hold each event's actions next to
    the steps that run with it. Old links to a tab open its new place.
- **Your actions** for each event (no more "Extra:"): actions you write, **a script you pick**, or **an automation
  you pick** (optionally skipping its conditions), with the event's values as variables.
- **Notifications**: each alert is Off, Once or **Repeat**. Safety stop, start refused and cooling available can
  repeat every N minutes, at most M times, until the alert no longer applies (the fan runs again, a start would be
  allowed, it's no longer cooler) or someone taps **Acknowledge**; an optional message when it clears. New alerts:
  cooling available, fan started, fan stopped, run mode on and off (all off to begin with). "Where and which" is now
  **Targets**; each alert's texts are under **Notification Strings**. Settings saved as true / false still work.
- **Removed**: Copy values from other entities, and the old option pages (Configure opens the Airscape page;
  Reconfigure still changes the fan's address).

## v2026.12.14.4

- **Wake at dawn or sunrise**, with minutes before or after (e.g. 30 minutes before sunrise), as well as at a time.
  Uses your Home Assistant location; the page shows when the next wake is.
- The **Programs** tab is now **Actions**, and the extra actions moved into it: Sleep, Wake, Starting by hand, then
  one section for each event's extra actions (marked *set* when it has some). The Extra Actions tab is gone.
- Every section on the setting tabs folds, and all start folded, each showing a one-line summary. *Expand all* /
  *Collapse all* at the top of each tab. A section with a setting that needs fixing opens itself. On the Overview the fan and
  house sections always show; the **History Log** (was Activity) folds and starts folded.

## v2026.12.14.3

- **Export and import** (Airscape page → Settings): download every setting and the speed presets as a YAML file
  (the alarm code is left out), and import one. Importing lists every change before anything is saved; settings not
  in the file stay as they are; one bad value refuses the whole file; unknown settings are skipped and listed.
- Bypass notifications can be turned on or off for each bypass list.

## v2026.12.14.2

- **Airscape page**: every setting on its own tab (Programs, Safety, Temperatures, Shades, Alarm & Bypass,
  Notifications, Extra Actions, Settings), with searchable pickers, a position slider for each shade, steps you can
  add, move and remove, and one Save for each change. Bad values are shown in red and nothing is saved until they're
  fixed. It opens from the sidebar (**Airscape**, can be turned off) and from the integration's **Configure**.
  Admins only.
- **Overview** tab: the fan's state, the run mode, the speed (0 to the highest), the presets, the safety switches,
  Open / Close shades, Add an hour, the house temperatures and windows, the program running, the last stop and the
  activity log, refreshed every 3 seconds.
- Extra actions are written in YAML on the page and checked before they're saved.
- The alarm code is never sent back to the page.
- Changing a setting applies at once without reloading the fan, so a program that is running carries on. Only the
  poll interval, highest speed, door wait and failed polls reload it.

## v2026.12.14.1

First Ltek build, from quielb/hass-airscape 1.0.2. Same domain and unique IDs: it replaces that
integration in place.

**The fan**
- **Fan speed** number entity (`<mac>_fanspd`): brings back `number.airscape_3400_whf_fan_speed`.
- Talks to the fan directly, without the `airscape` library.
  - One queue for every request, so polls no longer overlap commands.
  - Each speed step is checked. A stuck fan gives an error instead of stopping silently.
  - Starting waits for the doors (up to 90 s).
  - The state updates right after a command.
- One missed poll no longer makes the entities unavailable; three in a row do.
- Turning the fan on without a speed uses the minimum speed; it was always speed 1. `speed_up` from
  off starts at the minimum speed.
- **Add time** gives an error when the fan is off; it used to do nothing.
- New sensors: **Timer ends** and **Energy** (kWh). New diagnostics, off by default: **Interlock 1 / 2**
  and **Setpoint**.
- CFM now has its unit (ft³/min). HA may ask once to update the statistics unit.

**Run modes and programs**
- **Run mode** select (Off / Multi Speed / Constant / No Fan) and **Low / Medium / High / Constant
  speed** presets. They're kept across restarts and usable while the fan is offline. They replace
  input_select / input_number helpers: **Configure → Copy values from other entities** copies the
  helpers' values over.
- **Programs**:
  - A sleep program starts from any entity and state after a delay. Its Multi Speed steps are
    configurable, and so is the Constant speed.
  - A wake time winds down a running fan; it never starts one that is off.
  - Any run-mode change, safety stop or fan stop cancels a program, and a program never restarts the
    fan after one.
- Starting the fan while the run mode is Off can set it to Constant.
- **Program** sensor.

**Safety**
- **Window stop**: every window closed for N seconds. Windows come from a label and/or a list of
  sensors, and unavailable ones are skipped.
- **Too-warm stop**: outdoor above indoor plus a margin, held for N minutes. It can also set the run
  mode Off.
- A switch to turn each stop off.
- **Start checks**: a start from Home Assistant is refused when every window is closed. It can also be
  refused unless an alarm panel is in an allowed state. A start at the wall with the windows closed is
  stopped.
- After the fan has been off for N seconds, the run mode can go Off.
- **Last stop** sensor with the reason: at the fan, in Home Assistant, timer, windows closed, too warm.

**House**
- **Temperatures**: indoor and outdoor groups of any number of sensors, combined by average, highest,
  lowest, median or first available. °C and °F are converted. There's a **Cooling available** binary
  sensor, and **Windows open**.
- **Shades**:
  - A list to open, each with its position, when the run mode is turned on: always, only after sunset,
    or never.
  - A list to close after the fan stops: close them, ask first through a notification with a button,
    or leave them.
  - **Open shades** / **Close shades** buttons.
- **Alarm**: when the run mode is turned on, disarm through House Modes (skipped if already in that
  mode), an alarm panel with a code, or a script. Bypass switches are kept on while the run mode
  isn't Off (or the fan runs), and turned back on if something turns them off.
- **Notifications** for safety stops, bypass, and refused starts.
- **Extra actions** for each event, and an `airscape_event` event for each: run mode on/off, fan
  started/stopped, safety stop, cooling available, start refused.
- **Activity** sensor: the integration's own log.

**Settings**
- Every value the integration uses can be set under **Configure**: delays, margins, steps, shade lists with a position for each shade (opening and closing), what a manual start does, whether Wake may start a fan, whether the window stop sets the run mode Off, the door wait, failed polls before unavailable, and every notification text. The README lists them all with their defaults.

**Setup**
- The same fan can't be added twice. Older entries get the fan's MAC as their ID. **Reconfigure**
  changes the fan's address.
- Removed a wrong device connection the original set (the config entry ID).
- Diagnostics download, with addresses and the alarm code removed.
- Brand icons.
