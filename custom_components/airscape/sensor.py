"""Sensor platform for the Airscape integration."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any

from homeassistant.components.sensor import (
    RestoreSensor,
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.const import (
    EntityCategory,
    UnitOfEnergy,
    UnitOfPower,
    UnitOfTemperature,
    UnitOfTime,
    UnitOfVolumeFlowRate,
)
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.util import dt as dt_util

from . import AirscapeConfigEntry
from .entity import AirscapeEngineEntity, AirscapeEntity

PARALLEL_UPDATES = 0


@dataclass(frozen=True, kw_only=True)
class AirscapeSensorDescription(SensorEntityDescription):
    """A sensor read straight from the fan's status."""

    value: Callable[[dict[str, Any]], Any]


def _temp(key: str, translation_key: str, enabled: bool = True) -> AirscapeSensorDescription:
    return AirscapeSensorDescription(
        key=key,
        translation_key=translation_key,
        device_class=SensorDeviceClass.TEMPERATURE,
        native_unit_of_measurement=UnitOfTemperature.FAHRENHEIT,
        state_class=SensorStateClass.MEASUREMENT,
        entity_registry_enabled_default=enabled,
        value=lambda d, k=key: d.get(k),
    )


# Keys are the ones the original integration used, so unique IDs (and entity IDs) stay.
SENSORS: tuple[AirscapeSensorDescription, ...] = (
    _temp("attic", "attic_temperature"),
    _temp("inside", "inside_temperature", enabled=False),
    _temp("oa", "outside_temperature", enabled=False),
    AirscapeSensorDescription(
        key="cfm",
        translation_key="cfm",
        native_unit_of_measurement=UnitOfVolumeFlowRate.CUBIC_FEET_PER_MINUTE,
        device_class=SensorDeviceClass.VOLUME_FLOW_RATE,
        state_class=SensorStateClass.MEASUREMENT,
        value=lambda d: d.get("cfm"),
    ),
    AirscapeSensorDescription(
        key="power",
        translation_key="power",
        device_class=SensorDeviceClass.POWER,
        native_unit_of_measurement=UnitOfPower.WATT,
        state_class=SensorStateClass.MEASUREMENT,
        value=lambda d: d.get("power"),
    ),
    AirscapeSensorDescription(
        key="timeremaining",
        translation_key="timer",
        device_class=SensorDeviceClass.DURATION,
        native_unit_of_measurement=UnitOfTime.MINUTES,
        value=lambda d: d.get("timeremaining"),
    ),
    AirscapeSensorDescription(
        key="setpoint",
        translation_key="setpoint",
        entity_category=EntityCategory.DIAGNOSTIC,
        entity_registry_enabled_default=False,
        value=lambda d: d.get("setpoint"),
    ),
)

TIMER_ENDS = SensorEntityDescription(
    key="timer_ends",
    translation_key="timer_ends",
    device_class=SensorDeviceClass.TIMESTAMP,
)
ENERGY = SensorEntityDescription(
    key="energy",
    translation_key="energy",
    device_class=SensorDeviceClass.ENERGY,
    native_unit_of_measurement=UnitOfEnergy.KILO_WATT_HOUR,
    state_class=SensorStateClass.TOTAL_INCREASING,
    suggested_display_precision=2,
)

INDOOR = SensorEntityDescription(
    key="indoor_temperature",
    translation_key="indoor_temperature",
    device_class=SensorDeviceClass.TEMPERATURE,
    state_class=SensorStateClass.MEASUREMENT,
)
OUTDOOR = SensorEntityDescription(
    key="outdoor_temperature",
    translation_key="outdoor_temperature",
    device_class=SensorDeviceClass.TEMPERATURE,
    state_class=SensorStateClass.MEASUREMENT,
)
LAST_STOP = SensorEntityDescription(key="last_stop", translation_key="last_stop")
PROGRAM = SensorEntityDescription(key="program", translation_key="program")
ACTIVITY = SensorEntityDescription(
    key="activity", translation_key="activity", entity_category=EntityCategory.DIAGNOSTIC
)

# A power reading older than this is not stretched across the gap (HA restart, fan offline).
MAX_ENERGY_GAP = timedelta(minutes=5)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: AirscapeConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Add the sensors."""
    coordinator = entry.runtime_data
    entities: list[SensorEntity] = [AirscapeSensor(coordinator, d) for d in SENSORS]
    entities += [
        AirscapeTimerEnds(coordinator, TIMER_ENDS),
        AirscapeEnergy(coordinator, ENERGY),
        AirscapeHouseTemperature(coordinator, INDOOR),
        AirscapeHouseTemperature(coordinator, OUTDOOR),
        AirscapeLastStop(coordinator, LAST_STOP),
        AirscapeProgram(coordinator, PROGRAM),
        AirscapeActivity(coordinator, ACTIVITY),
    ]
    async_add_entities(entities)


class AirscapeSensor(AirscapeEntity, SensorEntity):
    """A value from the fan's status."""

    entity_description: AirscapeSensorDescription

    @property
    def native_value(self) -> Any:
        return self.entity_description.value(self.data)


class AirscapeTimerEnds(AirscapeEntity, SensorEntity):
    """When the shut-off timer runs out (unknown when no timer is running)."""

    _attr_icon = "mdi:timer-outline"
    _ends: datetime | None = None

    @callback
    def _handle_coordinator_update(self) -> None:
        minutes = self.data.get("timeremaining") or 0
        if not minutes or not self.data.get("fanspd"):
            self._ends = None
        else:
            ends = dt_util.utcnow() + timedelta(minutes=minutes)
            # The fan counts whole minutes: don't move the time on every poll.
            if self._ends is None or abs((ends - self._ends).total_seconds()) > 90:
                self._ends = ends.replace(second=0, microsecond=0)
        super()._handle_coordinator_update()

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        self._handle_coordinator_update()

    @property
    def native_value(self) -> datetime | None:
        return self._ends


class AirscapeEnergy(AirscapeEntity, RestoreSensor):
    """Energy used, added up from the fan's power reading. Kept across restarts."""

    _total: float = 0.0
    _last: tuple[datetime, float] | None = None

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        last = await self.async_get_last_sensor_data()
        if last is not None and last.native_value is not None:
            try:
                self._total = float(last.native_value)
            except (TypeError, ValueError):
                self._total = 0.0

    @callback
    def _handle_coordinator_update(self) -> None:
        now = dt_util.utcnow()
        power = self.data.get("power")
        if power is not None and self._last is not None:
            then, last_power = self._last
            if now - then <= MAX_ENERGY_GAP:
                hours = (now - then).total_seconds() / 3600
                self._total += (last_power + power) / 2 * hours / 1000
        self._last = (now, power) if power is not None else None
        super()._handle_coordinator_update()

    @property
    def native_value(self) -> float:
        return round(self._total, 4)


class AirscapeHouseTemperature(AirscapeEngineEntity, SensorEntity):
    """Indoor / outdoor temperature, combined from the sensors chosen in the options."""

    @property
    def native_unit_of_measurement(self) -> str:
        return self.hass.config.units.temperature_unit

    @property
    def native_value(self) -> float | None:
        if self.entity_description.key == "indoor_temperature":
            return self.engine.indoor
        return self.engine.outdoor

    @property
    def extra_state_attributes(self) -> dict:
        indoor = self.entity_description.key == "indoor_temperature"
        rule = self.engine.opt("indoor_rule" if indoor else "outdoor_rule")
        used = self.engine.indoor_used if indoor else self.engine.outdoor_used
        return {"rule": rule, "sensors": used}


class AirscapeLastStop(AirscapeEngineEntity, SensorEntity):
    """Why the fan last stopped."""

    _attr_icon = "mdi:fan-alert"

    @property
    def native_value(self) -> str | None:
        stop = self.engine.last_stop
        return stop["reason"] if stop else None

    @property
    def extra_state_attributes(self) -> dict:
        stop = self.engine.last_stop or {}
        return {"time": stop.get("time"), "blocked": self.engine.blocked_reason}


class AirscapeProgram(AirscapeEngineEntity, SensorEntity):
    """The program running now, e.g. "Sleep: medium at 23:45"."""

    _attr_icon = "mdi:timeline-clock-outline"

    @property
    def native_value(self) -> str:
        return self.engine.program_text()


class AirscapeActivity(AirscapeEngineEntity, SensorEntity):
    """The integration's own log: the newest line, with recent lines as an attribute."""

    _attr_icon = "mdi:text-box-outline"

    @property
    def native_value(self) -> str | None:
        return self.engine.log[0]["text"][:255] if self.engine.log else None

    @property
    def extra_state_attributes(self) -> dict:
        return {"log": list(self.engine.log)[:20]}
