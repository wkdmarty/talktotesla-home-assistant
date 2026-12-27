"""Status sensors from the TalkToTesla vehicle summary."""

from __future__ import annotations

from homeassistant.components.sensor import SensorEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import PERCENTAGE, UnitOfLength
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import DOMAIN
from .entity import TalkToTeslaEntity


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    coordinator = hass.data[DOMAIN][entry.entry_id]["coordinator"]
    entities = []
    for item in coordinator.data.get("vehicles") or []:
        vin = str(item.get("vin") or "")
        if not vin:
            continue
        entities.append(TalkToTeslaSensor(coordinator, vin, "battery", "Battery", PERCENTAGE))
        entities.append(TalkToTeslaSensor(coordinator, vin, "range", "Range", UnitOfLength.MILES))
        entities.append(TalkToTeslaSensor(coordinator, vin, "charging", "Charging", None))
    async_add_entities(entities)


class TalkToTeslaSensor(TalkToTeslaEntity, SensorEntity):
    def __init__(self, coordinator, vin: str, key: str, name: str, unit: str | None) -> None:
        super().__init__(coordinator, vin)
        self._key = key
        self._attr_name = name
        self._attr_unique_id = f"{vin}_{key}"
        self._attr_native_unit_of_measurement = unit

    @property
    def native_value(self):
        charge = self.summary.get("charge_state")
        charge = charge if isinstance(charge, dict) else {}
        if self._key == "battery":
            return charge.get("battery_level")
        if self._key == "range":
            return charge.get("battery_range")
        return charge.get("charging_state") or self.summary.get("state")
