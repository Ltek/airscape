"""Number platform: the fan's speed, and the speed presets used by the run modes."""

from __future__ import annotations

from homeassistant.components.number import (
    NumberEntity,
    NumberEntityDescription,
    NumberMode,
    RestoreNumber,
)
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from . import AirscapeConfigEntry
from .const import SPEED_PRESETS
from .entity import AirscapeEngineEntity, AirscapeEntity

PARALLEL_UPDATES = 0

# Unique ID "<mac>_fanspd", the same as the number entity HA already has in its registry.
FAN_SPEED = NumberEntityDescription(
    key="fanspd",
    translation_key="fan_speed",
    native_min_value=0,
    native_step=1,
    mode=NumberMode.AUTO,
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: AirscapeConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Add the numbers."""
    coordinator = entry.runtime_data
    entities: list[NumberEntity] = [AirscapeFanSpeed(coordinator, FAN_SPEED)]
    entities += [
        AirscapeSpeedPreset(
            coordinator,
            NumberEntityDescription(
                key=key,
                translation_key=key,
                native_min_value=1,
                native_step=1,
                mode=NumberMode.BOX,
                entity_category=EntityCategory.CONFIG,
            ),
            default,
        )
        for key, default in SPEED_PRESETS.items()
    ]
    async_add_entities(entities)


class AirscapeFanSpeed(AirscapeEntity, NumberEntity):
    """The fan's speed: 0 = off."""

    _attr_icon = "mdi:fan"

    @property
    def native_max_value(self) -> float:
        return self.coordinator.client.max_speed

    @property
    def native_value(self) -> float | None:
        return self.data.get("fanspd")

    async def async_set_native_value(self, value: float) -> None:
        await self.engine.async_set_speed(int(round(value)), "Fan speed set in Home Assistant")


class AirscapeSpeedPreset(AirscapeEngineEntity, RestoreNumber):
    """A speed the run modes use (low / medium / high / constant). Kept across restarts."""

    def __init__(self, coordinator, description, default: int) -> None:
        super().__init__(coordinator, description)
        self._default = default

    @property
    def native_max_value(self) -> float:
        return self.coordinator.client.max_speed

    async def async_added_to_hass(self) -> None:
        last = await self.async_get_last_number_data()
        if last is not None and last.native_value is not None:
            self.engine.restore_preset(self.entity_description.key, float(last.native_value))
        await super().async_added_to_hass()

    @property
    def native_value(self) -> float:
        return self.engine.presets.get(self.entity_description.key, float(self._default))

    async def async_set_native_value(self, value: float) -> None:
        self.engine.set_preset(self.entity_description.key, float(int(round(value))))
