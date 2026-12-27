"""Climate entity for a TalkToTesla vehicle."""

from __future__ import annotations

from typing import Any

from homeassistant.components.climate import ClimateEntity, ClimateEntityFeature, HVACMode
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import UnitOfTemperature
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
    async_add_entities(TalkToTeslaClimate(coordinator, vin) for vin in vins)


class TalkToTeslaClimate(TalkToTeslaEntity, ClimateEntity):
    _attr_name = "Climate"
    _attr_temperature_unit = UnitOfTemperature.CELSIUS
    _attr_hvac_modes = [HVACMode.OFF, HVACMode.HEAT_COOL]
    _attr_supported_features = ClimateEntityFeature.TARGET_TEMPERATURE

    def __init__(self, coordinator, vin: str) -> None:
        super().__init__(coordinator, vin)
        self._attr_unique_id = f"{vin}_climate"

    @property
    def _climate(self) -> dict[str, Any]:
        row = self.summary.get("climate_state")
        return row if isinstance(row, dict) else {}

    @property
    def current_temperature(self) -> float | None:
        value = self._climate.get("inside_temp")
        return float(value) if value is not None else None

    @property
    def target_temperature(self) -> float | None:
        value = self._climate.get("driver_temp_setting")
        return float(value) if value is not None else None

    @property
    def hvac_mode(self) -> HVACMode:
        if self._climate.get("is_climate_on"):
            return HVACMode.HEAT_COOL
        return HVACMode.OFF

    async def async_set_hvac_mode(self, hvac_mode: HVACMode) -> None:
        action = "climate_start" if hvac_mode != HVACMode.OFF else "climate_stop"
        await self.coordinator.client.command(self.vin, action)
        await self.coordinator.async_request_refresh()

    async def async_set_temperature(self, **kwargs: Any) -> None:
        temp = kwargs.get("temperature")
        if temp is None:
            return
        await self.coordinator.client.command(
            self.vin,
            "climate_temp",
            {"driver": float(temp), "passenger": float(temp)},
        )
        await self.coordinator.async_request_refresh()
