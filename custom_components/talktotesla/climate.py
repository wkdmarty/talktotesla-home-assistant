"""Climate entity for a TalkToTesla vehicle."""

from __future__ import annotations

from typing import Any

from homeassistant.components.climate import (
    ClimateEntity,
    ClimateEntityFeature,
    HVACMode,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import ATTR_TEMPERATURE, UnitOfTemperature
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
    """Set up the climate entity for each vehicle."""
    coordinator = hass.data[DOMAIN][entry.entry_id]["coordinator"]
    vins = [
        str(item.get("vin"))
        for item in coordinator.data.get("vehicles") or []
        if item.get("vin")
    ]
    async_add_entities(TalkToTeslaClimate(coordinator, vin) for vin in vins)


class TalkToTeslaClimate(TalkToTeslaEntity, ClimateEntity):
    """Cabin climate for one vehicle."""

    _attr_translation_key = "climate"
    _attr_native_temperature_unit = UnitOfTemperature.CELSIUS
    _attr_hvac_modes = [HVACMode.OFF, HVACMode.HEAT_COOL]
    _attr_supported_features = (
        ClimateEntityFeature.TARGET_TEMPERATURE
        | ClimateEntityFeature.TURN_ON
        | ClimateEntityFeature.TURN_OFF
    )
    _attr_min_temp = 15
    _attr_max_temp = 28
    _attr_target_temperature_step = 0.5

    def __init__(self, coordinator, vin: str) -> None:
        super().__init__(coordinator, vin)
        self._attr_unique_id = f"{vin}_climate"

    @property
    def _climate(self) -> dict[str, Any]:
        row = self.summary.get("climate_state")
        return row if isinstance(row, dict) else {}

    @property
    def native_current_temperature(self) -> float | None:
        """Return the cabin temperature."""
        value = self._climate.get("inside_temp")
        return float(value) if value is not None else None

    @property
    def native_target_temperature(self) -> float | None:
        """Return the driver temperature setpoint."""
        value = self._climate.get("driver_temp_setting")
        return float(value) if value is not None else None

    @property
    def hvac_mode(self) -> HVACMode:
        """Return heat/cool when climate is on, otherwise off."""
        if self._climate.get("is_climate_on"):
            return HVACMode.HEAT_COOL
        return HVACMode.OFF

    async def async_set_hvac_mode(self, hvac_mode: HVACMode) -> None:
        """Start or stop climate."""
        action = "climate_start" if hvac_mode != HVACMode.OFF else "climate_stop"
        await self._async_command(action)

    async def async_turn_on(self) -> None:
        """Turn climate on."""
        await self._async_command("climate_start")

    async def async_turn_off(self) -> None:
        """Turn climate off."""
        await self._async_command("climate_stop")

    async def async_set_temperature(self, **kwargs: Any) -> None:
        """Set the cabin temperature."""
        temp = kwargs.get(ATTR_TEMPERATURE)
        if temp is None:
            return
        try:
            await self.coordinator.client.command(
                self.vin,
                "climate_temp",
                {"driver": float(temp), "passenger": float(temp)},
            )
        except TalkToTeslaApiError as err:
            raise HomeAssistantError(
                "TalkToTesla could not set the cabin temperature"
            ) from err
        await self.coordinator.async_request_refresh()

    async def _async_command(self, action: str) -> None:
        try:
            await self.coordinator.client.command(self.vin, action)
        except TalkToTeslaApiError as err:
            raise HomeAssistantError(
                f"TalkToTesla could not send {action}"
            ) from err
        await self.coordinator.async_request_refresh()
