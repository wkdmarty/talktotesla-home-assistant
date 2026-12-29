"""Poll TalkToTesla without waking a sleeping car."""

from __future__ import annotations

from datetime import timedelta
import logging
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryAuthFailed
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .api import TalkToTeslaApiError, TalkToTeslaClient
from .const import DOMAIN, SCAN_INTERVAL_SECONDS

_LOGGER = logging.getLogger(__name__)


class TalkToTeslaCoordinator(DataUpdateCoordinator[dict[str, Any]]):
    """Refresh the vehicle list, then a summary only while a car is online."""

    def __init__(
        self,
        hass: HomeAssistant,
        client: TalkToTeslaClient,
        entry: ConfigEntry,
    ) -> None:
        super().__init__(
            hass,
            _LOGGER,
            config_entry=entry,
            name=DOMAIN,
            update_interval=timedelta(seconds=SCAN_INTERVAL_SECONDS),
        )
        self.client = client

    async def _async_update_data(self) -> dict[str, Any]:
        try:
            vehicles = await self.client.list_vehicles()
        except TalkToTeslaApiError as exc:
            if exc.status in {401, 403}:
                raise ConfigEntryAuthFailed(str(exc)) from exc
            raise UpdateFailed(str(exc)) from exc
        summaries: dict[str, Any] = {}
        for vehicle in vehicles:
            vin = str(vehicle.get("vin") or "")
            if not vin:
                continue
            state = str(vehicle.get("state") or "")
            if state != "online":
                summaries[vin] = dict(vehicle)
                continue
            try:
                summaries[vin] = await self.client.vehicle_summary(vin)
            except TalkToTeslaApiError as exc:
                if exc.status in {401, 403}:
                    raise ConfigEntryAuthFailed(str(exc)) from exc
                summaries[vin] = dict(vehicle)
        return {"vehicles": vehicles, "summaries": summaries}

    async def async_refresh_vehicle(self, vin: str) -> dict[str, Any]:
        """Refresh one vehicle summary without waiting for the poll interval."""
        vehicles = await self.client.list_vehicles()
        listed = next(
            (item for item in vehicles if str(item.get("vin") or "") == vin),
            None,
        )
        if listed is None:
            raise TalkToTeslaApiError(404, {"error": "unknown_vin"})
        if str(listed.get("state") or "") == "online":
            summary = await self.client.vehicle_summary(vin)
        else:
            summary = dict(listed)
        data = dict(self.data or {})
        summaries = dict(data.get("summaries") or {})
        summaries[vin] = summary
        data["vehicles"] = vehicles
        data["summaries"] = summaries
        self.async_set_updated_data(data)
        return summary
