"""Wake and charge buttons for a TalkToTesla vehicle."""

from __future__ import annotations

from homeassistant.components.button import ButtonEntity
from homeassistant.config_entries import ConfigEntry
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
        entities.append(TalkToTeslaButton(coordinator, vin, "wake", "Wake"))
        entities.append(TalkToTeslaButton(coordinator, vin, "charge_start", "Charge start"))
        entities.append(TalkToTeslaButton(coordinator, vin, "charge_stop", "Charge stop"))
    async_add_entities(entities)


class TalkToTeslaButton(TalkToTeslaEntity, ButtonEntity):
    def __init__(self, coordinator, vin: str, action: str, name: str) -> None:
        super().__init__(coordinator, vin)
        self._action = action
        self._attr_name = name
        self._attr_unique_id = f"{vin}_{action}"

    async def async_press(self) -> None:
        await self.coordinator.client.command(self.vin, self._action)
        if self._action != "wake":
            await self.coordinator.async_request_refresh()
