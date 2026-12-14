"""Button platform for the Airscape integration."""

from __future__ import annotations

from homeassistant.components.button import ButtonEntity, ButtonEntityDescription
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from . import AirscapeConfigEntry
from .entity import AirscapeEntity

PARALLEL_UPDATES = 0

ADD_TIME = ButtonEntityDescription(key="add_time", translation_key="add_time")


async def async_setup_entry(
    hass: HomeAssistant,
    entry: AirscapeConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Add the buttons."""
    async_add_entities([AirscapeAddTime(entry.runtime_data, ADD_TIME)])


class AirscapeAddTime(AirscapeEntity, ButtonEntity):
    """Add one hour to the fan's shut-off timer."""

    _attr_icon = "mdi:timer-plus-outline"

    async def async_press(self) -> None:
        if not self.data.get("fanspd"):
            raise HomeAssistantError("The fan is off: start it before adding time")
        client = self.coordinator.client
        await self.coordinator.async_run(client.async_add_hour)
