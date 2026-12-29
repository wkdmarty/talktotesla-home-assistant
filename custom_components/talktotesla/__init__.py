"""TalkToTesla Home Assistant integration."""

from __future__ import annotations

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant
from homeassistant.helpers import config_entry_oauth2_flow
from homeassistant.helpers.typing import ConfigType

from .api import TalkToTeslaClient
from .const import CONF_API_BASE, CONF_PIN, DEFAULT_API_BASE, DOMAIN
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


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    """Register the public TalkToTesla OAuth client."""
    _ = config
    config_entry_oauth2_flow.async_register_implementation(
        hass,
        DOMAIN,
        TalkToTeslaOAuth2Implementation(hass, DOMAIN),
    )
    return True


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Set up TalkToTesla from a config entry."""
    implementation = await config_entry_oauth2_flow.async_get_config_entry_implementation(
        hass, entry
    )
    session = config_entry_oauth2_flow.OAuth2Session(hass, entry, implementation)
    api_base = str(entry.data.get(CONF_API_BASE) or DEFAULT_API_BASE)
    pin = str(entry.options.get(CONF_PIN) or "")
    client = TalkToTeslaClient(hass, session, api_base, pin=pin)
    coordinator = TalkToTeslaCoordinator(hass, client, entry)
    await coordinator.async_config_entry_first_refresh()
    hass.data.setdefault(DOMAIN, {})[entry.entry_id] = {
        "client": client,
        "coordinator": coordinator,
    }
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    entry.async_on_unload(entry.add_update_listener(_async_reload))
    return True


async def _async_reload(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """Reload the entry after options change."""
    await hass.config_entries.async_reload(entry.entry_id)


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Unload a TalkToTesla config entry."""
    unloaded = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    if unloaded:
        hass.data.get(DOMAIN, {}).pop(entry.entry_id, None)
    return unloaded
