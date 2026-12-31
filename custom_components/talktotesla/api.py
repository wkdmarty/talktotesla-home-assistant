"""HTTPS client for the TalkToTesla fleet API."""

from __future__ import annotations

from typing import Any

from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.config_entry_oauth2_flow import OAuth2Session

from .const import PIN_HEADER, PIN_SETTINGS_PATH, SUPPORTED_COMMANDS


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
    ) -> None:
        self._hass = hass
        self._session = session
        self._api_base = api_base.rstrip("/")

    async def _request(
        self,
        method: str,
        path: str,
        *,
        json_body: dict[str, Any] | None = None,
        pin: str | None = None,
    ) -> dict[str, Any]:
        await self._session.async_ensure_token_valid()
        token = self._session.token["access_token"]
        headers = {
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json",
        }
        body = dict(json_body) if json_body is not None else None
        if pin:
            # Documented fleet contract: JSON pin, with the header accepted too.
            body = dict(body or {})
            body["pin"] = pin
            headers[PIN_HEADER] = pin
        resp = await async_get_clientsession(self._hass).request(
            method,
            f"{self._api_base}{path}",
            headers=headers,
            json=body,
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

    async def pin_settings(self) -> dict[str, Any]:
        """Return the account PIN requirement map.

        The deployed backend does not expose this yet. Callers treat a missing
        endpoint as an unknown map rather than inventing PIN defaults.
        """
        return await self._request("GET", PIN_SETTINGS_PATH)

    async def command(
        self,
        vin: str,
        action: str,
        body: dict[str, Any] | None = None,
        *,
        pin: str | None = None,
    ) -> dict[str, Any]:
        """Send one fleet command. The PIN is used for this request only."""
        data = dict(body or {})
        data.pop("pin", None)
        command_name = action.replace("/", "_")
        if command_name not in SUPPORTED_COMMANDS:
            raise TalkToTeslaApiError(400, {"error": "unsupported_command"})
        path_action = command_name.replace("_", "/")
        return await self._request(
            "POST",
            f"/fleet/vehicles/{vin}/{path_action}",
            json_body=data,
            pin=pin or None,
        )
