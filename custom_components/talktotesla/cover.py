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
# Both TalkToTesla commands are toggles, so direction is decided from fresh state.
_COVERS = (
    ("trunk", "trunk_open", "trunk_close", "rt", "boot", True),
    ("frunk", "frunk_open", None, "ft", "frunk", False),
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
        for action, open_action, close_action, state_key, translation_key, can_close in _COVERS:
            entities.append(
                TalkToTeslaCover(
                    coordinator,
                    vin,
                    action,
                    open_action,
                    close_action,
                    state_key,
                    translation_key,
                    can_close,
                )
            )
    async_add_entities(entities)


class TalkToTeslaCover(TalkToTeslaEntity, CoverEntity):
    """Boot can open and close. Frunk can only open. Both commands are toggles."""

    def __init__(
        self,
        coordinator,
        vin: str,
        action: str,
        open_action: str,
        close_action: str | None,
        state_key: str,
        translation_key: str,
        can_close: bool,
    ) -> None:
        super().__init__(coordinator, vin)
        self._action = action
        self._open_action = open_action
        self._close_action = close_action
        self._state_key = state_key
        self._label = "boot" if action == "trunk" else "frunk"
        self._attr_translation_key = translation_key
        self._attr_unique_id = f"{vin}_{action}"
        self._attr_supported_features = CoverEntityFeature.OPEN
        if can_close:
            self._attr_supported_features |= CoverEntityFeature.CLOSE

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
        """Open the boot or frunk only when fresh state says it is closed."""
        _ = kwargs
        closed = await self._async_fresh_closed()
        if closed is None:
            raise HomeAssistantError(
                f"Cannot open the {self._label} because its state is unknown"
            )
        if closed is False:
            raise HomeAssistantError(
                f"Cannot open the {self._label} because it is already open"
            )
        await self._async_send(self._open_action, "open")

    async def async_close_cover(self, **kwargs: Any) -> None:
        """Close the boot only when fresh state says it is open."""
        _ = kwargs
        if not self._close_action:
            raise HomeAssistantError("The frunk cannot be closed remotely")
        closed = await self._async_fresh_closed()
        if closed is None:
            raise HomeAssistantError(
                "Cannot close the boot because its state is unknown"
            )
        if closed is True:
            raise HomeAssistantError(
                "Cannot close the boot because it is already closed"
            )
        await self._async_send(self._close_action, "close")

    async def _async_fresh_closed(self) -> bool | None:
        """Refresh this vehicle, then return the latest closed state."""
        try:
            await self.coordinator.async_refresh_vehicle(self.vin)
        except TalkToTeslaApiError as err:
            raise HomeAssistantError(
                f"Cannot move the {self._label} because the car state could not be refreshed"
            ) from err
        return self.is_closed

    async def _async_send(self, action: str, verb: str) -> None:
        try:
            await self.coordinator.client.command(self.vin, action)
        except TalkToTeslaApiError as err:
            raise HomeAssistantError(
                f"TalkToTesla could not {verb} the {self._label}"
            ) from err
        await self.coordinator.async_refresh_vehicle(self.vin)
