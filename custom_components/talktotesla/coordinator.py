"""Poll TalkToTesla without waking a sleeping car."""

from __future__ import annotations

from datetime import timedelta
import logging
import time
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryAuthFailed
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .api import TalkToTeslaApiError, TalkToTeslaClient
from .const import ACTION_PIN_SERVICE, DOMAIN, PIN_REFRESH_SECONDS, SCAN_INTERVAL_SECONDS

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
        self.pin_commands: dict[str, bool] = {}
        self.pin_services: dict[str, bool] = {}
        self.pin_set: bool | None = None
        self.pin_settings_known = False
        self._pin_fetched_at = 0.0
        self._pin_settings_warning_logged = False

    def pin_required(self, action: str) -> bool:
        """Return True only when the backend map says this action needs a PIN."""
        if not self.pin_settings_known:
            return False
        key = action.replace("/", "_")
        service = ACTION_PIN_SERVICE.get(key, key)
        aliases = {key, service}
        if service == "trunk":
            aliases.update({"trunk", "trunk_open", "trunk_close"})
        elif service == "frunk":
            aliases.update({"frunk", "frunk_open", "frunk_close"})
        return any(self.pin_commands.get(alias) for alias in aliases)

    def pin_required_services(self) -> list[str]:
        """Return backend services that currently require a PIN."""
        source = self.pin_services or self.pin_commands
        return sorted(key for key, required in source.items() if required)

    async def async_refresh_pin_settings(self, *, force: bool = False) -> None:
        """Reload which commands need a PIN. A missing endpoint leaves the map unknown."""
        if (
            not force
            and self.pin_settings_known
            and (time.monotonic() - self._pin_fetched_at) < PIN_REFRESH_SECONDS
        ):
            return
        previous = (
            self.pin_settings_known,
            dict(self.pin_commands),
            dict(self.pin_services),
            self.pin_set,
        )
        try:
            payload = await self.client.pin_settings()
        except TalkToTeslaApiError as exc:
            if exc.status in {401}:
                raise ConfigEntryAuthFailed(str(exc)) from exc
            if exc.status == 404:
                self.pin_settings_known = False
                self.pin_commands = {}
                self.pin_services = {}
                self._pin_fetched_at = time.monotonic()
                self._warn_pin_settings_once(
                    "TalkToTesla did not return PIN settings; a supplied PIN will be sent with the command"
                )
                self._notify_if_pin_map_changed(previous)
                return
            self._warn_pin_settings_once(
                f"TalkToTesla PIN settings refresh failed: {exc}"
            )
            return
        merged: dict[str, bool] = {}
        services: dict[str, bool] = {}
        raw_services = payload.get("services")
        if isinstance(raw_services, dict):
            services = {str(key): bool(value) for key, value in raw_services.items()}
        for field in ("services", "commands", "pin_required"):
            table = payload.get(field)
            if isinstance(table, dict):
                merged.update({str(key): bool(value) for key, value in table.items()})
        if not merged:
            _LOGGER.warning("TalkToTesla PIN settings response had no command map")
            return
        self.pin_commands = merged
        self.pin_services = services or dict(merged)
        if "pin_set" in payload:
            self.pin_set = bool(payload.get("pin_set"))
        self.pin_settings_known = True
        self._pin_fetched_at = time.monotonic()
        self._pin_settings_warning_logged = False
        self._notify_if_pin_map_changed(previous)

    def _warn_pin_settings_once(self, message: str) -> None:
        """Log a PIN-settings problem once until a later refresh succeeds."""
        if self._pin_settings_warning_logged:
            return
        self._pin_settings_warning_logged = True
        _LOGGER.warning(message)

    def _notify_if_pin_map_changed(
        self,
        previous: tuple[bool, dict[str, bool], dict[str, bool], bool | None],
    ) -> None:
        """Tell entities when the PIN map changes, without polling the car."""
        current = (
            self.pin_settings_known,
            self.pin_commands,
            self.pin_services,
            self.pin_set,
        )
        if current != previous:
            self.async_update_listeners()

    async def _async_update_data(self) -> dict[str, Any]:
        await self.async_refresh_pin_settings(force=True)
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
