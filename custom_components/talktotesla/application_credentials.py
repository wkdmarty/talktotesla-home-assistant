"""OAuth application credentials for TalkToTesla."""

from __future__ import annotations

from homeassistant.components.application_credentials import (
    AuthorizationServer,
    ClientCredential,
)
from homeassistant.core import HomeAssistant
from homeassistant.helpers.config_entry_oauth2_flow import AbstractOAuth2Implementation

from .const import DEFAULT_API_BASE, OAUTH_AUTHORIZE_PATH, OAUTH_TOKEN_PATH
from .oauth import TalkToTeslaOAuth2Implementation


async def async_get_authorization_server(hass: HomeAssistant) -> AuthorizationServer:
    """Return the TalkToTesla authorization server."""
    _ = hass
    return AuthorizationServer(
        authorize_url=f"{DEFAULT_API_BASE}{OAUTH_AUTHORIZE_PATH}",
        token_url=f"{DEFAULT_API_BASE}{OAUTH_TOKEN_PATH}",
    )


async def async_get_auth_implementation(
    hass: HomeAssistant, auth_domain: str, credential: ClientCredential
) -> AbstractOAuth2Implementation:
    """Return a PKCE implementation for optional user-supplied credentials."""
    return TalkToTeslaOAuth2Implementation(
        hass,
        auth_domain,
        credential.client_id,
        authorize_url=f"{DEFAULT_API_BASE}{OAUTH_AUTHORIZE_PATH}",
        token_url=f"{DEFAULT_API_BASE}{OAUTH_TOKEN_PATH}",
        client_secret=credential.client_secret or "",
    )
