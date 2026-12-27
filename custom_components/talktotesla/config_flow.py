"""Config flow for TalkToTesla."""

from __future__ import annotations

from typing import Any

from homeassistant import config_entries
from homeassistant.helpers import config_entry_oauth2_flow
import voluptuous as vol

from .const import CONF_PIN, DOMAIN


class TalkToTeslaOAuth2FlowHandler(
    config_entry_oauth2_flow.AbstractOAuth2FlowHandler,
    domain=DOMAIN,
):
    """Link a TalkToTesla account with OAuth."""

    DOMAIN = DOMAIN

    @property
    def logger(self):
        import logging

        return logging.getLogger(__name__)

    async def async_oauth_create_entry(self, data: dict[str, Any]):
        return self.async_create_entry(title="TalkToTesla", data=data)

    @staticmethod
    def async_get_options_flow(config_entry: config_entries.ConfigEntry):
        return TalkToTeslaOptionsFlow(config_entry)


class TalkToTeslaOptionsFlow(config_entries.OptionsFlow):
    """Store the command PIN used for gated services."""

    def __init__(self, config_entry: config_entries.ConfigEntry) -> None:
        self.config_entry = config_entry

    async def async_step_init(self, user_input: dict[str, Any] | None = None):
        if user_input is not None:
            return self.async_create_entry(title="", data=user_input)
        current = str(self.config_entry.options.get(CONF_PIN) or "")
        return self.async_show_form(
            step_id="init",
            data_schema=vol.Schema({vol.Optional(CONF_PIN, default=current): str}),
        )
