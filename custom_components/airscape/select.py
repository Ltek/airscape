"""Select platform: the run mode."""

from __future__ import annotations

from homeassistant.components.select import SelectEntity, SelectEntityDescription
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.helpers.restore_state import RestoreEntity

from . import AirscapeConfigEntry
from .const import RUN_MODE_OFF, RUN_MODES
from .entity import AirscapeEntity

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


class AirscapeRunMode(AirscapeEntity, SelectEntity, RestoreEntity):
    """Off / Multi Speed / Constant / No Fan. Kept across restarts.

    The state is the label itself ("Multi Speed"), as the input_select it replaces had.
    """

    _attr_icon = "mdi:fan-auto"
    _attr_current_option = RUN_MODE_OFF

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        last = await self.async_get_last_state()
        if last is not None and last.state in RUN_MODES:
            self._attr_current_option = last.state

    @property
    def available(self) -> bool:
        # A setting: usable even while the fan can't be reached.
        return True

    async def async_select_option(self, option: str) -> None:
        self._attr_current_option = option
        self.async_write_ha_state()
