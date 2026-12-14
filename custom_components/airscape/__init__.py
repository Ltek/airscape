"""Airscape (Ltek): AirScape whole house fans with Gen2 controls."""

from __future__ import annotations

import logging

from homeassistant.config_entries import ConfigEntry, ConfigEntryState
from homeassistant.const import CONF_HOST, Platform
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryNotReady
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .api import AirscapeClient, AirscapeError
from .const import (
    CONF_DOOR_TIMEOUT,
    CONF_MAX_SPEED,
    CONF_SCAN_INTERVAL,
    CONF_SIDEBAR,
    DEFAULT_SCAN_INTERVAL,
    DEFAULTS,
    DOMAIN,
)
from .coordinator import AirscapeCoordinator
from .engine import AirscapeEngine

_LOGGER = logging.getLogger(__name__)

PLATFORMS: list[Platform] = [
    Platform.BINARY_SENSOR,
    Platform.BUTTON,
    Platform.FAN,
    Platform.NUMBER,
    Platform.SELECT,
    Platform.SENSOR,
    Platform.SWITCH,
]

type AirscapeConfigEntry = ConfigEntry[AirscapeCoordinator]


async def async_setup_entry(hass: HomeAssistant, entry: AirscapeConfigEntry) -> bool:
    """Set up a fan from a config entry."""
    client = AirscapeClient(
        session=async_get_clientsession(hass),
        host=entry.data[CONF_HOST],
        max_speed_override=int(entry.options.get(CONF_MAX_SPEED, 0)) or None,
        door_timeout=float(entry.options.get(CONF_DOOR_TIMEOUT, DEFAULTS[CONF_DOOR_TIMEOUT])),
    )
    try:
        await client.async_get_status()
    except AirscapeError as err:
        raise ConfigEntryNotReady(
            f"Unable to reach the AirScape fan at {entry.data[CONF_HOST]}: {err}"
        ) from err

    mac = dr.format_mac(client.data["macaddr"])
    if entry.unique_id is None:
        # Entries made by the original integration never stored the fan's MAC.
        hass.config_entries.async_update_entry(entry, unique_id=mac)

    coordinator = AirscapeCoordinator(
        hass,
        entry,
        client,
        int(entry.options.get(CONF_SCAN_INTERVAL, DEFAULT_SCAN_INTERVAL)),
    )
    await coordinator.async_config_entry_first_refresh()
    coordinator.engine = AirscapeEngine(hass, coordinator)
    entry.runtime_data = coordinator

    _fix_device_connections(hass, entry, mac)

    # Entities restore the run mode, presets and switches into the engine as they are added,
    # so the engine starts after them.
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    await coordinator.engine.async_start()
    entry.async_on_unload(coordinator.engine.async_stop)
    coordinator.options_seen = dict(entry.options)
    entry.async_on_unload(entry.add_update_listener(_async_options_updated))

    from .admin import async_setup_admin  # noqa: PLC0415

    await async_setup_admin(hass)
    return True


def _fix_device_connections(hass: HomeAssistant, entry: ConfigEntry, mac: str) -> None:
    """The original integration put the entry ID in the device's connections: remove it.

    The device is identified by (airscape, mac) only, as before.
    """
    registry = dr.async_get(hass)
    for device in dr.async_entries_for_config_entry(registry, entry.entry_id):
        if (DOMAIN, mac) in device.identifiers and device.connections:
            registry.async_update_device(device.id, new_connections=set())


async def async_unload_entry(hass: HomeAssistant, entry: AirscapeConfigEntry) -> bool:
    """Unload a config entry."""
    unloaded = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    others = [
        e for e in hass.config_entries.async_entries(DOMAIN)
        if e.entry_id != entry.entry_id and e.state is ConfigEntryState.LOADED
    ]
    if unloaded and not others:
        from .admin import async_remove_panel  # noqa: PLC0415

        async_remove_panel(hass)
    return unloaded


async def _async_options_updated(hass: HomeAssistant, entry: AirscapeConfigEntry) -> None:
    """Apply changed options: the fan's connection needs a reload; the rest applies in place."""
    from .admin import CONNECTION_KEYS, async_register_panel  # noqa: PLC0415

    coordinator = entry.runtime_data
    before = getattr(coordinator, "options_seen", {})
    after = dict(entry.options)
    coordinator.options_seen = after
    changed = {k for k in set(before) | set(after) if before.get(k) != after.get(k)}
    if changed & set(CONNECTION_KEYS):
        await hass.config_entries.async_reload(entry.entry_id)
        return
    if CONF_SIDEBAR in changed:
        await async_register_panel(hass)
    if changed - {CONF_SIDEBAR}:
        await coordinator.engine.async_reconfigure()
