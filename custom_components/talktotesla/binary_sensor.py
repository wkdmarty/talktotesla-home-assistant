"""Online binary sensor for a TalkToTesla vehicle."""

from __future__ import annotations

from homeassistant.components.binary_sensor import (
    BinarySensorDeviceClass,
    BinarySensorEntity,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import DOMAIN
from .entity import TalkToTeslaEntity

PARALLEL_UPDATES = 0


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up the online binary sensor for each vehicle."""
    coordinator = hass.data[DOMAIN][entry.entry_id]["coordinator"]
    vins = [
        str(item.get("vin"))
        for item in coordinator.data.get("vehicles") or []
        if item.get("vin")
    ]
    async_add_entities(TalkToTeslaOnline(coordinator, vin) for vin in vins)


class TalkToTeslaOnline(TalkToTeslaEntity, BinarySensorEntity):
    """Report whether Tesla currently lists the car as online."""

    _attr_translation_key = "online"
    _attr_device_class = BinarySensorDeviceClass.CONNECTIVITY

    def __init__(self, coordinator, vin: str) -> None:
        super().__init__(coordinator, vin)
        self._attr_unique_id = f"{vin}_online"

    @property
    def is_on(self) -> bool:
        """Return True when the vehicle is online."""
        return str(self.summary.get("state") or "") == "online"
