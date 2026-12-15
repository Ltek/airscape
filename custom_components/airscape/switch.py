"""Switch platform: turn each safety stop on or off."""

from __future__ import annotations

from typing import Any

from homeassistant.components.switch import SwitchEntity, SwitchEntityDescription
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.helpers.restore_state import RestoreEntity

from . import AirscapeConfigEntry
from .engine import SAFETY_TOO_WARM, SAFETY_WINDOWS
from .entity import AirscapeEngineEntity

PARALLEL_UPDATES = 0

SWITCHES = (
    SwitchEntityDescription(
        key=SAFETY_WINDOWS, translation_key=SAFETY_WINDOWS, entity_category=EntityCategory.CONFIG
    ),
    SwitchEntityDescription(
        key=SAFETY_TOO_WARM, translation_key=SAFETY_TOO_WARM, entity_category=EntityCategory.CONFIG
    ),
)

HIBERNATE = SwitchEntityDescription(key="hibernate", translation_key="hibernate")


async def async_setup_entry(
    hass: HomeAssistant,
    entry: AirscapeConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Add the safety switches."""
    coordinator = entry.runtime_data
    async_add_entities(
        [*(AirscapeSafetySwitch(coordinator, d) for d in SWITCHES), AirscapeHibernate(coordinator, HIBERNATE)]
    )


class AirscapeSafetySwitch(AirscapeEngineEntity, SwitchEntity, RestoreEntity):
    """A safety stop. On by default; kept across restarts."""

    _attr_icon = "mdi:shield-check"

    async def async_added_to_hass(self) -> None:
        last = await self.async_get_last_state()
        if last is not None and last.state in ("on", "off"):
            self.engine.restore_safety(self.entity_description.key, last.state == "on")
        await super().async_added_to_hass()

    @property
    def is_on(self) -> bool:
        return self.engine.safety.get(self.entity_description.key, True)

    async def async_turn_on(self, **kwargs: Any) -> None:
        self.engine.set_safety(self.entity_description.key, True)

    async def async_turn_off(self, **kwargs: Any) -> None:
        self.engine.set_safety(self.entity_description.key, False)


class AirscapeHibernate(AirscapeEngineEntity, SwitchEntity, RestoreEntity):
    """The off-season: the run mode is Off and locked, and (by default) the fan never runs. Kept across restarts."""

    @property
    def icon(self) -> str:
        return "mdi:sleep" if self.is_on else "mdi:fan-clock"

    async def async_added_to_hass(self) -> None:
        last = await self.async_get_last_state()
        if last is not None and last.state in ("on", "off"):
            self.engine.restore_hibernate(last.state == "on")
        await super().async_added_to_hass()

    @property
    def is_on(self) -> bool:
        return self.engine.hibernating

    @property
    def extra_state_attributes(self) -> dict:
        snap = self.engine.season_snapshot()
        return {k: snap[k] for k in ("hibernate_since", "in_season", "next_change", "pending")}

    async def async_turn_on(self, **kwargs: Any) -> None:
        await self.engine.async_set_hibernate(True, "Switched on")

    async def async_turn_off(self, **kwargs: Any) -> None:
        await self.engine.async_set_hibernate(False, "Switched off")
