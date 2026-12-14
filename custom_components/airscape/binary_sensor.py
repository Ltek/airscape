"""Binary sensor platform for the Airscape integration."""

from __future__ import annotations

from homeassistant.components.binary_sensor import (
    BinarySensorDeviceClass,
    BinarySensorEntity,
    BinarySensorEntityDescription,
)
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from . import AirscapeConfigEntry
from .entity import AirscapeEntity

PARALLEL_UPDATES = 0

BINARY_SENSORS: tuple[BinarySensorEntityDescription, ...] = (
    # Same key as the original integration ("Door Moving").
    BinarySensorEntityDescription(
        key="doorinprocess",
        translation_key="door_moving",
        device_class=BinarySensorDeviceClass.MOVING,
        entity_registry_enabled_default=False,
    ),
    # The controller's two interlock inputs. Off by default: turn them on to see whether
    # anything is wired to them on your fan.
    BinarySensorEntityDescription(
        key="interlock1",
        translation_key="interlock_1",
        entity_category=EntityCategory.DIAGNOSTIC,
        entity_registry_enabled_default=False,
    ),
    BinarySensorEntityDescription(
        key="interlock2",
        translation_key="interlock_2",
        entity_category=EntityCategory.DIAGNOSTIC,
        entity_registry_enabled_default=False,
    ),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: AirscapeConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Add the binary sensors."""
    async_add_entities(
        AirscapeBinarySensor(entry.runtime_data, d) for d in BINARY_SENSORS
    )


class AirscapeBinarySensor(AirscapeEntity, BinarySensorEntity):
    """A yes/no value from the fan's status."""

    @property
    def is_on(self) -> bool | None:
        value = self.data.get(self.entity_description.key)
        return None if value is None else bool(value)
