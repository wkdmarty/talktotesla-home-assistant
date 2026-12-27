"""Lock entity for a TalkToTesla vehicle."""

from __future__ import annotations

from typing import Any

from homeassistant.components.lock import LockEntity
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
    vins = [str(item.get("vin")) for item in coordinator.data.get("vehicles") or [] if item.get("vin")]
    async_add_entities(TalkToTeslaLock(coordinator, vin) for vin in vins)


class TalkToTeslaLock(TalkToTeslaEntity, LockEntity):
    _attr_name = "Lock"

    def __init__(self, coordinator, vin: str) -> None:
        super().__init__(coordinator, vin)
        self._attr_unique_id = f"{vin}_lock"

    @property
    def is_locked(self) -> bool | None:
        state = self.summary.get("vehicle_state")
        if isinstance(state, dict) and "locked" in state:
            return bool(state.get("locked"))
        return None

    async def async_lock(self, **kwargs: Any) -> None:
        await self.coordinator.client.command(self.vin, "lock")
        await self.coordinator.async_request_refresh()

    async def async_unlock(self, **kwargs: Any) -> None:
        await self.coordinator.client.command(self.vin, "unlock")
        await self.coordinator.async_request_refresh()
