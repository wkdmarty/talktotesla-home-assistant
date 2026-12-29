"""Wake, charge, and boombox buttons for a TalkToTesla vehicle."""

from __future__ import annotations

from homeassistant.components.button import ButtonEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .commands import async_send_command
from .const import DOMAIN
from .entity import TalkToTeslaEntity

PARALLEL_UPDATES = 0

_BUTTONS = ("wake", "charge_start", "charge_stop", "fart")


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up command buttons for each vehicle."""
    coordinator = hass.data[DOMAIN][entry.entry_id]["coordinator"]
    entities: list[TalkToTeslaButton] = []
    for item in coordinator.data.get("vehicles") or []:
        vin = str(item.get("vin") or "")
        if not vin:
            continue
        for action in _BUTTONS:
            entities.append(TalkToTeslaButton(coordinator, vin, action))
    async_add_entities(entities)


class TalkToTeslaButton(TalkToTeslaEntity, ButtonEntity):
    """One command button for a vehicle."""

    def __init__(self, coordinator, vin: str, action: str) -> None:
        super().__init__(coordinator, vin)
        self._action = action
        self._attr_translation_key = action
        self._attr_unique_id = f"{vin}_{action}"

    @property
    def available(self) -> bool:
        """Hide a button while that command needs a PIN prompt."""
        if self._action != "wake" and self.coordinator.pin_required(self._action):
            return False
        return super().available

    async def async_press(self) -> None:
        """Send the button command."""
        if self._action != "wake" and self.coordinator.pin_required(self._action):
            raise HomeAssistantError(
                "Enter the TalkToTesla PIN on the matching PIN control"
            )
        await async_send_command(
            self.coordinator,
            self.vin,
            self._action,
            label=f"send {self._action}",
        )
        if self._action not in {"wake", "fart"}:
            await self.coordinator.async_request_refresh()
