"""Select platform: the run mode."""

from __future__ import annotations

from homeassistant.components.select import SelectEntity, SelectEntityDescription
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.helpers.restore_state import RestoreEntity

from . import AirscapeConfigEntry
from .const import RUN_MODES
from .entity import AirscapeEngineEntity

PARALLEL_UPDATES = 0

RUN_MODE = SelectEntityDescription(
    key="run_mode",
    translation_key="run_mode",
    options=RUN_MODES,
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: AirscapeConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Add the run mode."""
    async_add_entities([AirscapeRunMode(entry.runtime_data, RUN_MODE)])


class AirscapeRunMode(AirscapeEngineEntity, SelectEntity, RestoreEntity):
    """Off / Multi Speed / Constant / No Fan. Kept across restarts.

    The state is the label itself ("Multi Speed"), as the input_select it replaces had.
    """

    _attr_icon = "mdi:fan-auto"

    async def async_added_to_hass(self) -> None:
        last = await self.async_get_last_state()
        if last is not None:
            self.engine.restore_run_mode(last.state)
        await super().async_added_to_hass()

    @property
    def current_option(self) -> str:
        return self.engine.run_mode

    async def async_select_option(self, option: str) -> None:
        await self.engine.async_set_run_mode(option, "Set in Home Assistant")
