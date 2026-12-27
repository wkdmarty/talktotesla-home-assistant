"""OAuth application credentials for TalkToTesla."""

from __future__ import annotations

from homeassistant.components.application_credentials import AuthorizationServer
from homeassistant.core import HomeAssistant
from homeassistant.helpers.config_entry_oauth2_flow import (
    LocalOAuth2Implementation,
)

from .const import CLIENT_ID, DEFAULT_API_BASE, OAUTH_AUTHORIZE_PATH, OAUTH_TOKEN_PATH


async def async_get_authorization_server(hass: HomeAssistant) -> AuthorizationServer:
    _ = hass
    return AuthorizationServer(
        authorize_url=f"{DEFAULT_API_BASE}{OAUTH_AUTHORIZE_PATH}",
        token_url=f"{DEFAULT_API_BASE}{OAUTH_TOKEN_PATH}",
    )


async def async_get_auth_implementation(hass, auth_domain, credential):
    """Use the public TalkToTesla client id when the user has not added credentials."""
    client_id = getattr(credential, "client_id", None) or CLIENT_ID
    client_secret = getattr(credential, "client_secret", None) or ""
    return LocalOAuth2Implementation(
        hass,
        auth_domain,
        client_id,
        f"{DEFAULT_API_BASE}{OAUTH_AUTHORIZE_PATH}",
        f"{DEFAULT_API_BASE}{OAUTH_TOKEN_PATH}",
        client_secret=client_secret,
    )
