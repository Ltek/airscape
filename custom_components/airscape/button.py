"""Button platform for the Airscape integration."""

from __future__ import annotations

from homeassistant.components.button import ButtonEntity, ButtonEntityDescription
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from . import AirscapeConfigEntry
from .entity import AirscapeEngineEntity, AirscapeEntity

PARALLEL_UPDATES = 0

ADD_TIME = ButtonEntityDescription(key="add_time", translation_key="add_time")
OPEN_SHADES = ButtonEntityDescription(key="open_shades", translation_key="open_shades")
CLOSE_SHADES = ButtonEntityDescription(key="close_shades", translation_key="close_shades")


async def async_setup_entry(
    hass: HomeAssistant,
    entry: AirscapeConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Add the buttons."""
    coordinator = entry.runtime_data
    async_add_entities(
        [
            AirscapeAddTime(coordinator, ADD_TIME),
            AirscapeShadesButton(coordinator, OPEN_SHADES),
            AirscapeShadesButton(coordinator, CLOSE_SHADES),
        ]
    )


class AirscapeAddTime(AirscapeEntity, ButtonEntity):
    """Add one hour to the fan's shut-off timer."""

    _attr_icon = "mdi:timer-plus-outline"

    async def async_press(self) -> None:
        if not self.data.get("fanspd"):
            raise HomeAssistantError("The fan is off: start it before adding time")
        client = self.coordinator.client
        await self.coordinator.async_run(client.async_add_hour)


class AirscapeShadesButton(AirscapeEngineEntity, ButtonEntity):
    """Open the airflow shades / close the shades (lists set in the integration's options)."""

    @property
    def icon(self) -> str:
        return "mdi:roller-shade" if self.entity_description.key == "open_shades" else (
            "mdi:roller-shade-closed"
        )

    async def async_press(self) -> None:
        if self.entity_description.key == "open_shades":
            if not self.engine.opt("open_shades"):
                raise HomeAssistantError("No shades to open: set them in the integration's options")
            await self.engine.async_open_shades()
        else:
            if not self.engine.opt("close_shades"):
                raise HomeAssistantError("No shades to close: set them in the integration's options")
            await self.engine.async_close_shades()
