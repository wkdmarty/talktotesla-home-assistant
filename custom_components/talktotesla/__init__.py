"""TalkToTesla Home Assistant integration."""

from __future__ import annotations

import voluptuous as vol

from datetime import timedelta

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant, ServiceCall
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import config_entry_oauth2_flow
from homeassistant.helpers.event import async_track_time_interval
from homeassistant.helpers.service import async_register_admin_service
from homeassistant.helpers.typing import ConfigType

from .api import TalkToTeslaClient
from .commands import async_send_command, raise_for_closure_result
from .const import (
    CONF_API_BASE,
    CONF_PIN,
    DEFAULT_API_BASE,
    DOMAIN,
    PIN_REFRESH_SECONDS,
    SUPPORTED_COMMANDS,
)
from .coordinator import TalkToTeslaCoordinator
from .oauth import TalkToTeslaOAuth2Implementation

PLATFORMS = [
    Platform.LOCK,
    Platform.CLIMATE,
    Platform.COVER,
    Platform.SENSOR,
    Platform.BINARY_SENSOR,
    Platform.BUTTON,
]

SERVICE_COMMAND = "command"
_CLOSURE_ACTIONS = {"trunk_open", "trunk_close", "frunk_open", "frunk_close"}


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    """Register the public TalkToTesla OAuth client."""
    _ = config
    config_entry_oauth2_flow.async_register_implementation(
        hass,
        DOMAIN,
        TalkToTeslaOAuth2Implementation(hass, DOMAIN),
    )
    return True


def _drop_stored_pin(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """Remove a PIN saved by an older version. The PIN is never kept."""
    data = dict(entry.data)
    options = dict(entry.options)
    changed = False
    if CONF_PIN in data:
        data.pop(CONF_PIN)
        changed = True
    if CONF_PIN in options:
        options.pop(CONF_PIN)
        changed = True
    if changed:
        hass.config_entries.async_update_entry(entry, data=data, options=options)


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Set up TalkToTesla from a config entry."""
    _drop_stored_pin(hass, entry)
    implementation = await config_entry_oauth2_flow.async_get_config_entry_implementation(
        hass, entry
    )
    session = config_entry_oauth2_flow.OAuth2Session(hass, entry, implementation)
    api_base = str(entry.data.get(CONF_API_BASE) or DEFAULT_API_BASE)
    client = TalkToTeslaClient(hass, session, api_base)
    coordinator = TalkToTeslaCoordinator(hass, client, entry)
    await coordinator.async_config_entry_first_refresh()
    hass.data.setdefault(DOMAIN, {})[entry.entry_id] = {
        "client": client,
        "coordinator": coordinator,
    }
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    _async_register_services(hass)

    async def _async_refresh_pin_map(_now) -> None:
        """Refresh only the PIN map. This GET does not wake the car."""
        await coordinator.async_refresh_pin_settings(force=True)

    entry.async_on_unload(
        async_track_time_interval(
            hass,
            _async_refresh_pin_map,
            timedelta(seconds=PIN_REFRESH_SECONDS),
        )
    )
    return True


def _async_register_services(hass: HomeAssistant) -> None:
    """Register the command service used by automations."""
    if hass.services.has_service(DOMAIN, SERVICE_COMMAND):
        return

    async def _async_handle_command(call: ServiceCall) -> None:
        vin = str(call.data["vin"])
        action = str(call.data["action"]).replace("/", "_")
        pin = call.data.get("pin")
        coordinator = _coordinator_for_vin(hass, vin)
        payload = await async_send_command(
            coordinator,
            vin,
            action,
            pin=str(pin) if pin else None,
            label=action.replace("_", " "),
        )
        if action in _CLOSURE_ACTIONS:
            label = "boot" if action.startswith("trunk") else "frunk"
            verb = "close" if action.endswith("close") else "open"
            raise_for_closure_result(payload, label=label, verb=verb)
        await coordinator.async_refresh_vehicle(vin)

    async_register_admin_service(
        hass,
        DOMAIN,
        SERVICE_COMMAND,
        _async_handle_command,
        schema=vol.Schema(
            {
                vol.Required("vin"): str,
                vol.Required("action"): vol.In(SUPPORTED_COMMANDS),
                vol.Optional("pin"): str,
            }
        ),
    )


def _coordinator_for_vin(hass: HomeAssistant, vin: str) -> TalkToTeslaCoordinator:
    for item in hass.data.get(DOMAIN, {}).values():
        coordinator = item.get("coordinator")
        if coordinator is None:
            continue
        for vehicle in coordinator.data.get("vehicles") or []:
            if str(vehicle.get("vin") or "") == vin:
                return coordinator
    raise HomeAssistantError("That vehicle is not on the linked TalkToTesla account")


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Unload a TalkToTesla config entry."""
    unloaded = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    if unloaded:
        hass.data.get(DOMAIN, {}).pop(entry.entry_id, None)
        if not hass.data.get(DOMAIN):
            hass.services.async_remove(DOMAIN, SERVICE_COMMAND)
    return unloaded
