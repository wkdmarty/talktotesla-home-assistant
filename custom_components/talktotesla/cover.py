"""Trunk and frunk covers for a TalkToTesla vehicle."""

from __future__ import annotations

from typing import Any

from homeassistant.components.cover import CoverEntity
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
        entities.append(TalkToTeslaCover(coordinator, vin, "trunk", "Boot"))
        entities.append(TalkToTeslaCover(coordinator, vin, "frunk", "Frunk"))
    async_add_entities(entities)


class TalkToTeslaCover(TalkToTeslaEntity, CoverEntity):
    def __init__(self, coordinator, vin: str, action: str, name: str) -> None:
        super().__init__(coordinator, vin)
        self._action = action
        self._attr_name = name
        self._attr_unique_id = f"{vin}_{action}"

    async def async_open_cover(self, **kwargs: Any) -> None:
        await self.coordinator.client.command(self.vin, self._action)
        await self.coordinator.async_request_refresh()

    async def async_close_cover(self, **kwargs: Any) -> None:
        await self.coordinator.client.command(self.vin, self._action)
        await self.coordinator.async_request_refresh()
