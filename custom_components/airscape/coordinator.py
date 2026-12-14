"""Data coordinator for the Airscape integration."""

from __future__ import annotations

import logging
from collections.abc import Awaitable, Callable
from datetime import timedelta
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .api import AirscapeClient, AirscapeError
from .const import CONF_FAILURES, DEFAULTS, DOMAIN

_LOGGER = logging.getLogger(__name__)


class AirscapeCoordinator(DataUpdateCoordinator[dict[str, Any]]):
    """Polls the fan and runs its commands."""

    config_entry: ConfigEntry

    def __init__(
        self,
        hass: HomeAssistant,
        entry: ConfigEntry,
        client: AirscapeClient,
        scan_interval: int,
    ) -> None:
        super().__init__(
            hass,
            _LOGGER,
            config_entry=entry,
            name=f"{DOMAIN} {client.host}",
            update_interval=timedelta(seconds=scan_interval),
        )
        self.client = client
        self.engine = None  # AirscapeEngine, set in async_setup_entry
        self.options_seen: dict[str, Any] = {}
        self._failures = 0

    async def _async_update_data(self) -> dict[str, Any]:
        try:
            data = await self.client.async_get_status()
        except AirscapeError as err:
            self._failures += 1
            allowed = int(self.config_entry.options.get(CONF_FAILURES, DEFAULTS[CONF_FAILURES]))
            if self.data is not None and self._failures < allowed:
                _LOGGER.debug(
                    "Poll %s failed (%s), keeping the last state: %s",
                    self._failures,
                    allowed,
                    err,
                )
                return self.data
            raise UpdateFailed(f"Error talking to the fan: {err}") from err
        self._failures = 0
        return dict(data)

    async def async_run(
        self, command: Callable[[], Awaitable[dict[str, Any]]]
    ) -> dict[str, Any]:
        """Run a fan command and publish the state it left the fan in."""
        try:
            data = await command()
        except AirscapeError as err:
            # The fan may have moved part of the way: refresh so HA shows where it is.
            await self.async_request_refresh()
            raise HomeAssistantError(str(err)) from err
        self._failures = 0
        self.async_set_updated_data(dict(data))
        return data
