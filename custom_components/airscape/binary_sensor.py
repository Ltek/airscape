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
from .entity import AirscapeEngineEntity, AirscapeEntity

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

COOLING = BinarySensorEntityDescription(key="cooling_available", translation_key="cooling_available")
WINDOWS = BinarySensorEntityDescription(
    key="windows_open", translation_key="windows_open", device_class=BinarySensorDeviceClass.WINDOW
)

ONLINE = BinarySensorEntityDescription(
    key="online", translation_key="online", device_class=BinarySensorDeviceClass.CONNECTIVITY,
    entity_category=EntityCategory.DIAGNOSTIC,
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: AirscapeConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Add the binary sensors."""
    coordinator = entry.runtime_data
    entities: list[BinarySensorEntity] = [
        AirscapeBinarySensor(coordinator, d) for d in BINARY_SENSORS
    ]
    entities += [
        AirscapeHouseBinarySensor(coordinator, COOLING),
        AirscapeHouseBinarySensor(coordinator, WINDOWS),
        AirscapeOnline(coordinator, ONLINE),
    ]
    async_add_entities(entities)


class AirscapeBinarySensor(AirscapeEntity, BinarySensorEntity):
    """A yes/no value from the fan's status."""

    @property
    def is_on(self) -> bool | None:
        value = self.data.get(self.entity_description.key)
        return None if value is None else bool(value)


class AirscapeHouseBinarySensor(AirscapeEngineEntity, BinarySensorEntity):
    """Cooling available (outside cooler than inside) / any window open."""

    @property
    def icon(self) -> str | None:
        if self.entity_description.key == "cooling_available":
            return "mdi:snowflake-thermometer"
        return None

    @property
    def is_on(self) -> bool | None:
        if self.entity_description.key == "cooling_available":
            return self.engine.cooling_available
        return self.engine.windows_open

    @property
    def extra_state_attributes(self) -> dict:
        if self.entity_description.key == "windows_open":
            return {"windows": self.engine.windows}
        return {"indoor": self.engine.indoor, "outdoor": self.engine.outdoor}


class AirscapeOnline(AirscapeEngineEntity, BinarySensorEntity):
    """Whether the fan answers (the watchdog's view: a missed poll or two don't count)."""

    @property
    def is_on(self) -> bool:
        return self.coordinator.last_update_success

    @property
    def extra_state_attributes(self) -> dict:
        snap = self.engine.season_snapshot()
        return {"offline_since": snap["offline_since"], "watchdog": snap["watchdog_on"]}
