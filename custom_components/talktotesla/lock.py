"""Lock entity for a TalkToTesla vehicle."""

from __future__ import annotations

from typing import Any

from homeassistant.components.lock import LockEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .api import TalkToTeslaApiError
from .const import DOMAIN
from .entity import TalkToTeslaEntity

PARALLEL_UPDATES = 0


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up the lock entity for each vehicle."""
    coordinator = hass.data[DOMAIN][entry.entry_id]["coordinator"]
    vins = [
        str(item.get("vin"))
        for item in coordinator.data.get("vehicles") or []
        if item.get("vin")
    ]
    async_add_entities(TalkToTeslaLock(coordinator, vin) for vin in vins)


class TalkToTeslaLock(TalkToTeslaEntity, LockEntity):
    """Door lock for one vehicle."""

    _attr_translation_key = "lock"

    def __init__(self, coordinator, vin: str) -> None:
        super().__init__(coordinator, vin)
        self._attr_unique_id = f"{vin}_lock"

    @property
    def is_locked(self) -> bool | None:
        """Return True if locked, False if unlocked, or None if unknown."""
        state = self.summary.get("vehicle_state")
        if isinstance(state, dict) and "locked" in state:
            return bool(state.get("locked"))
        return None

    async def async_lock(self, **kwargs: Any) -> None:
        """Lock the vehicle."""
        _ = kwargs
        await self._async_command("lock")

    async def async_unlock(self, **kwargs: Any) -> None:
        """Unlock the vehicle."""
        _ = kwargs
        await self._async_command("unlock")

    async def _async_command(self, action: str) -> None:
        try:
            await self.coordinator.client.command(self.vin, action)
        except TalkToTeslaApiError as err:
            raise HomeAssistantError(f"TalkToTesla could not {action} the car") from err
        await self.coordinator.async_request_refresh()
