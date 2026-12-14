"""Base entity for the Airscape integration."""

from __future__ import annotations

from homeassistant.helpers import device_registry as dr
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.entity import EntityDescription
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN
from .coordinator import AirscapeCoordinator


class AirscapeEntity(CoordinatorEntity[AirscapeCoordinator]):
    """An entity of one fan.

    Unique IDs are "<mac>_<key>", the same as the original integration, so existing entities
    (and their entity IDs and history) are kept.
    """

    _attr_has_entity_name = True

    def __init__(
        self, coordinator: AirscapeCoordinator, description: EntityDescription
    ) -> None:
        super().__init__(coordinator)
        self.entity_description = description
        data = coordinator.data
        self.mac = dr.format_mac(data["macaddr"])
        self._attr_unique_id = f"{self.mac}_{description.key}"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, self.mac)},
            name=f"AirScape {data['model']}",
            manufacturer="AirScape",
            model=data["model"],
            sw_version=data.get("softver"),
            configuration_url=f"http://{coordinator.client.host}",
        )

    @property
    def data(self) -> dict:
        """Latest fan status."""
        return self.coordinator.data

    @property
    def engine(self):
        """The run-mode engine."""
        return self.coordinator.engine


class AirscapeEngineEntity(AirscapeEntity):
    """An entity that shows the engine's state (run mode, presets, house values).

    It stays available while the fan can't be reached.
    """

    @property
    def available(self) -> bool:
        return True

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        self.async_on_remove(self.engine.add_listener(self.async_write_ha_state))
