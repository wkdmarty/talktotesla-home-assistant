"""Boot and frunk covers for a TalkToTesla vehicle."""

from __future__ import annotations

from typing import Any

from homeassistant.components.cover import CoverEntity, CoverEntityFeature
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .api import TalkToTeslaApiError
from .const import DOMAIN
from .entity import TalkToTeslaEntity

PARALLEL_UPDATES = 0

# Tesla reports trunk/frunk as integers: 0 is closed, any other value is open.
_COVERS = (
    ("trunk", "trunk_open", "rt", "boot"),
    ("frunk", "frunk_open", "ft", "frunk"),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up boot and frunk covers from a config entry."""
    coordinator = hass.data[DOMAIN][entry.entry_id]["coordinator"]
    entities: list[TalkToTeslaCover] = []
    for item in coordinator.data.get("vehicles") or []:
        vin = str(item.get("vin") or "")
        if not vin:
            continue
        for action, open_action, state_key, translation_key in _COVERS:
            entities.append(
                TalkToTeslaCover(
                    coordinator, vin, action, open_action, state_key, translation_key
                )
            )
    async_add_entities(entities)


class TalkToTeslaCover(TalkToTeslaEntity, CoverEntity):
    """Open-only cover. Tesla trunk and frunk commands are toggles, not closes."""

    _attr_supported_features = CoverEntityFeature.OPEN

    def __init__(
        self,
        coordinator,
        vin: str,
        action: str,
        open_action: str,
        state_key: str,
        translation_key: str,
    ) -> None:
        super().__init__(coordinator, vin)
        self._action = action
        self._open_action = open_action
        self._state_key = state_key
        self._attr_translation_key = translation_key
        self._attr_unique_id = f"{vin}_{action}"

    @property
    def is_closed(self) -> bool | None:
        """Return True if closed, False if open, or None if unknown."""
        vehicle_state = self.summary.get("vehicle_state")
        if not isinstance(vehicle_state, dict) or self._state_key not in vehicle_state:
            return None
        value = vehicle_state.get(self._state_key)
        if value is None:
            return None
        try:
            return int(value) == 0
        except (TypeError, ValueError):
            return None

    async def async_open_cover(self, **kwargs: Any) -> None:
        """Open the boot or frunk."""
        _ = kwargs
        try:
            await self.coordinator.client.command(self.vin, self._open_action)
        except TalkToTeslaApiError as err:
            raise HomeAssistantError(
                f"TalkToTesla could not open the {self._action}"
            ) from err
        await self.coordinator.async_request_refresh()
