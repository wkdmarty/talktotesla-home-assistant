"""OAuth implementation for the public TalkToTesla Home Assistant client."""

from __future__ import annotations

from homeassistant.core import HomeAssistant
from homeassistant.helpers.config_entry_oauth2_flow import (
    LocalOAuth2ImplementationWithPkce,
)

from .const import CLIENT_ID, DEFAULT_API_BASE, OAUTH_AUTHORIZE_PATH, OAUTH_TOKEN_PATH


class TalkToTeslaOAuth2Implementation(LocalOAuth2ImplementationWithPkce):
    """Public TalkToTesla client using PKCE. The server does not use a secret."""

    def __init__(
        self,
        hass: HomeAssistant,
        domain: str,
        client_id: str = CLIENT_ID,
        *,
        authorize_url: str | None = None,
        token_url: str | None = None,
        client_secret: str = "",
    ) -> None:
        super().__init__(
            hass,
            domain,
            client_id,
            authorize_url
            or f"{DEFAULT_API_BASE}{OAUTH_AUTHORIZE_PATH}",
            token_url or f"{DEFAULT_API_BASE}{OAUTH_TOKEN_PATH}",
            client_secret=client_secret,
        )

    @property
    def name(self) -> str:
        """Return the display name of this implementation."""
        return "TalkToTesla"
