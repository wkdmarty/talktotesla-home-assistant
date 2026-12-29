"""Test TalkToTesla OAuth application credential wiring."""

from __future__ import annotations

import inspect

from homeassistant.core import HomeAssistant
from homeassistant.helpers.config_entry_oauth2_flow import LocalOAuth2Implementation

from custom_components.talktotesla.application_credentials import (
    async_get_auth_implementation,
)
from custom_components.talktotesla.oauth import TalkToTeslaOAuth2Implementation


class _Credential:
    client_id = "talktotesla-ha"
    client_secret = ""


async def test_application_credentials_use_pkce_argument_order(
    hass: HomeAssistant,
) -> None:
    """Build the OAuth implementation with authorize and token URLs in the right slots."""
    impl = await async_get_auth_implementation(hass, "talktotesla", _Credential())
    assert isinstance(impl, TalkToTeslaOAuth2Implementation)
    assert impl.client_id == "talktotesla-ha"
    assert impl.authorize_url.endswith("/ha/oauth/authorize")
    assert impl.token_url.endswith("/ha/oauth/token")
    signature = inspect.signature(LocalOAuth2Implementation.__init__)
    params = [name for name in signature.parameters if name != "self"]
    assert params[3:6] == ["client_secret", "authorize_url", "token_url"]
