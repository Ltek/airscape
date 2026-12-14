"""Diagnostics for the Airscape integration."""

from __future__ import annotations

from typing import Any

from homeassistant.components.diagnostics import async_redact_data
from homeassistant.const import CONF_HOST
from homeassistant.core import HomeAssistant

from . import AirscapeConfigEntry
from .const import VERSION

TO_REDACT = {CONF_HOST, "macaddr", "ipaddr", "dns", "unique_id", "alarm_code"}


async def async_get_config_entry_diagnostics(
    hass: HomeAssistant, entry: AirscapeConfigEntry
) -> dict[str, Any]:
    """Return the entry, its options and the fan's last status (addresses removed)."""
    coordinator = entry.runtime_data
    return {
        "version": VERSION,
        "entry": async_redact_data(
            {"data": dict(entry.data), "options": dict(entry.options), "unique_id": entry.unique_id},
            TO_REDACT,
        ),
        "max_speed": coordinator.client.max_speed,
        "last_update_success": coordinator.last_update_success,
        "status": async_redact_data(dict(coordinator.data or {}), TO_REDACT),
        "engine": coordinator.engine.snapshot() if coordinator.engine else None,
    }
