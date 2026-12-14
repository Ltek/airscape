"""Fan platform for the Airscape integration."""

from __future__ import annotations

import math
from typing import Any

from homeassistant.components.fan import (
    FanEntity,
    FanEntityDescription,
    FanEntityFeature,
)
from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_platform
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.util.percentage import (
    percentage_to_ranged_value,
    ranged_value_to_percentage,
)

from . import AirscapeConfigEntry
from .const import (
    CONF_MINIMUM_SPEED,
    DEFAULT_MINIMUM_SPEED,
    SERVICE_SLOW_DOWN,
    SERVICE_SPEED_UP,
    SERVICE_TURN_ON_TO_MINIMUM,
)
from .entity import AirscapeEntity

PARALLEL_UPDATES = 0

FAN = FanEntityDescription(key="fan", translation_key="fan")


async def async_setup_entry(
    hass: HomeAssistant,
    entry: AirscapeConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Add the fan."""
    platform = entity_platform.async_get_current_platform()
    platform.async_register_entity_service(SERVICE_SPEED_UP, None, "async_speed_up")
    platform.async_register_entity_service(SERVICE_SLOW_DOWN, None, "async_slow_down")
    platform.async_register_entity_service(
        SERVICE_TURN_ON_TO_MINIMUM, None, "async_turn_on_to_minimum"
    )
    async_add_entities([AirscapeFan(entry.runtime_data, FAN)])


class AirscapeFan(AirscapeEntity, FanEntity):
    """The whole house fan."""

    _attr_supported_features = (
        FanEntityFeature.TURN_ON | FanEntityFeature.TURN_OFF | FanEntityFeature.SET_SPEED
    )

    @property
    def _client(self):
        return self.coordinator.client

    @property
    def _range(self) -> tuple[int, int]:
        return (1, self._client.max_speed)

    @property
    def _minimum(self) -> int:
        entry = self.coordinator.config_entry
        return int(entry.options.get(CONF_MINIMUM_SPEED, DEFAULT_MINIMUM_SPEED))

    @property
    def is_on(self) -> bool:
        return bool(self.data.get("fanspd"))

    @property
    def speed_count(self) -> int:
        return self._client.max_speed

    @property
    def percentage(self) -> int:
        speed = self.data.get("fanspd") or 0
        if not speed:
            return 0
        return ranged_value_to_percentage(self._range, speed)

    def _speed_for(self, percentage: int) -> int:
        return math.ceil(percentage_to_ranged_value(self._range, percentage))

    async def async_turn_on(
        self,
        percentage: int | None = None,
        preset_mode: str | None = None,
        **kwargs: Any,
    ) -> None:
        """Turn on: to the speed asked for, else to the minimum speed."""
        speed = self._speed_for(percentage) if percentage else self._minimum
        await self.coordinator.async_run(lambda: self._client.async_set_speed(speed))

    async def async_turn_off(self, **kwargs: Any) -> None:
        await self.coordinator.async_run(self._client.async_turn_off)

    async def async_set_percentage(self, percentage: int) -> None:
        if not percentage:
            await self.async_turn_off()
            return
        speed = self._speed_for(percentage)
        await self.coordinator.async_run(lambda: self._client.async_set_speed(speed))

    async def async_speed_up(self) -> None:
        """One step faster; starts the fan at the minimum speed when it is off."""
        if not self.is_on:
            await self.async_turn_on_to_minimum()
            return
        await self.coordinator.async_run(self._client.async_speed_up)

    async def async_slow_down(self) -> None:
        """One step slower, never below the minimum speed."""
        if self.is_on and self.data["fanspd"] > self._minimum:
            await self.coordinator.async_run(self._client.async_slow_down)

    async def async_turn_on_to_minimum(self) -> None:
        """Turn on (or change) to the minimum speed."""
        speed = self._minimum
        await self.coordinator.async_run(lambda: self._client.async_set_speed(speed))
