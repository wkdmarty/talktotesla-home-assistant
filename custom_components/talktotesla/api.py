"""HTTPS client for the TalkToTesla fleet API."""

from __future__ import annotations

from typing import Any

from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.config_entry_oauth2_flow import OAuth2Session

from .const import PIN_SERVICES

_PIN_ACTIONS = PIN_SERVICES | frozenset(
    {
        "lock",
        "climate_start",
        "climate_stop",
        "charge_start",
        "charge_stop",
        "fart",
    }
)


class TalkToTeslaApiError(Exception):
    """Raised when the fleet API refuses or fails a request."""

    def __init__(self, status: int, payload: dict[str, Any] | None = None) -> None:
        self.status = status
        self.payload = payload or {}
        super().__init__(str(self.payload.get("error") or status))


class TalkToTeslaClient:
    """Call /fleet with the Home Assistant OAuth session."""

    def __init__(
        self,
        hass: HomeAssistant,
        session: OAuth2Session,
        api_base: str,
        pin: str = "",
    ) -> None:
        self._hass = hass
        self._session = session
        self._api_base = api_base.rstrip("/")
        self._pin = pin

    async def _request(
        self,
        method: str,
        path: str,
        *,
        json_body: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        await self._session.async_ensure_token_valid()
        token = self._session.token["access_token"]
        headers = {
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json",
        }
        resp = await async_get_clientsession(self._hass).request(
            method,
            f"{self._api_base}{path}",
            headers=headers,
            json=json_body,
        )
        try:
            payload = await resp.json(content_type=None)
        except Exception:  # noqa: BLE001
            payload = {"error": "bad_response"}
        if not isinstance(payload, dict):
            payload = {"error": "bad_response"}
        if resp.status >= 400:
            raise TalkToTeslaApiError(resp.status, payload)
        return payload

    async def list_vehicles(self) -> list[dict[str, Any]]:
        """Return the vehicles on the linked TalkToTesla account."""
        payload = await self._request("GET", "/fleet/vehicles")
        vehicles = payload.get("vehicles") or []
        return [item for item in vehicles if isinstance(item, dict)]

    async def vehicle_summary(self, vin: str) -> dict[str, Any]:
        """Return the cached or live summary for one vehicle."""
        payload = await self._request("GET", f"/fleet/vehicles/{vin}")
        vehicle = payload.get("vehicle")
        return vehicle if isinstance(vehicle, dict) else payload

    async def command(
        self,
        vin: str,
        action: str,
        body: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """Send a fleet command, attaching the PIN when one is saved."""
        data = dict(body or {})
        if self._pin and action in _PIN_ACTIONS:
            data["pin"] = self._pin
        path_action = action.replace("_", "/")
        return await self._request(
            "POST",
            f"/fleet/vehicles/{vin}/{path_action}",
            json_body=data,
        )
