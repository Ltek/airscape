# Changelog

## v2026.12.14.1

First Ltek build, from quielb/hass-airscape 1.0.2. Same domain and unique IDs: it replaces that
integration in place.

- **Fan speed** number entity (`<mac>_fanspd`): brings back `number.airscape_3400_whf_fan_speed`.
- **Run mode** select (Off / Multi Speed / Constant / No Fan) and **Low / Medium / High / Constant speed**
  presets, kept across restarts and usable while the fan is offline. They replace input_select /
  input_number helpers; **Configure → Copy values from other entities** copies the helpers' values over.
- New sensors: **Timer ends**, **Energy** (kWh). New off-by-default diagnostics: **Interlock 1 / 2**,
  **Setpoint**.
- Talks to the fan directly (no `airscape` library): one queue for every request, so polls no longer
  overlap commands; each speed step is checked; starting waits for the doors (up to 90 s); a stuck fan
  gives an error instead of stopping silently; the state updates right after a command.
- One missed poll no longer makes the entities unavailable (three in a row do).
- Turning the fan on without a speed uses the minimum speed (was always speed 1). `speed_up` from off
  starts at the minimum speed.
- **Add time** gives an error when the fan is off (it did nothing).
- The same fan can't be added twice; older entries get the fan's MAC as their ID. **Reconfigure** changes
  the fan's address.
- Removed a wrong device connection the original set (the config entry ID).
- Diagnostics download, with addresses removed.
- CFM now has its unit (ft³/min): HA may ask once to update the statistics unit.
