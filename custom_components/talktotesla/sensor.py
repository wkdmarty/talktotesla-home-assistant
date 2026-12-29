"""Status sensors from the TalkToTesla vehicle summary."""

from __future__ import annotations

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorStateClass,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import PERCENTAGE, UnitOfLength
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import DOMAIN
from .entity import TalkToTeslaEntity

PARALLEL_UPDATES = 0

_SENSORS = (
    ("battery", PERCENTAGE, SensorDeviceClass.BATTERY, SensorStateClass.MEASUREMENT),
    ("range", UnitOfLength.MILES, SensorDeviceClass.DISTANCE, SensorStateClass.MEASUREMENT),
    ("charging", None, None, None),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up battery, range, and charging sensors for each vehicle."""
    coordinator = hass.data[DOMAIN][entry.entry_id]["coordinator"]
    entities: list[TalkToTeslaSensor] = []
    for item in coordinator.data.get("vehicles") or []:
        vin = str(item.get("vin") or "")
        if not vin:
            continue
        for key, unit, device_class, state_class in _SENSORS:
            entities.append(
                TalkToTeslaSensor(coordinator, vin, key, unit, device_class, state_class)
            )
    async_add_entities(entities)


class TalkToTeslaSensor(TalkToTeslaEntity, SensorEntity):
    """One status reading from the vehicle summary."""

    def __init__(
        self,
        coordinator,
        vin: str,
        key: str,
        unit: str | None,
        device_class: SensorDeviceClass | None,
        state_class: SensorStateClass | None,
    ) -> None:
        super().__init__(coordinator, vin)
        self._key = key
        self._attr_translation_key = key
        self._attr_unique_id = f"{vin}_{key}"
        self._attr_native_unit_of_measurement = unit
        self._attr_device_class = device_class
        self._attr_state_class = state_class

    @property
    def native_value(self):
        """Return the current sensor value."""
        charge = self.summary.get("charge_state")
        charge = charge if isinstance(charge, dict) else {}
        if self._key == "battery":
            return charge.get("battery_level")
        if self._key == "range":
            return charge.get("battery_range")
        return charge.get("charging_state") or self.summary.get("state")
