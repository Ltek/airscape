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
from .entity import AirscapeEntity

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
        speed = int(round(value))
        client = self.coordinator.client
        await self.coordinator.async_run(lambda: client.async_set_speed(speed))


class AirscapeSpeedPreset(AirscapeEntity, RestoreNumber):
    """A speed the run modes use (low / medium / high / constant). Kept across restarts."""

    def __init__(self, coordinator, description, default: int) -> None:
        super().__init__(coordinator, description)
        self._attr_native_value = float(default)

    @property
    def native_max_value(self) -> float:
        return self.coordinator.client.max_speed

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        last = await self.async_get_last_number_data()
        if last is not None and last.native_value is not None:
            self._attr_native_value = last.native_value

    @property
    def available(self) -> bool:
        # A setting: usable even while the fan can't be reached.
        return True

    async def async_set_native_value(self, value: float) -> None:
        self._attr_native_value = float(int(round(value)))
        self.async_write_ha_state()
