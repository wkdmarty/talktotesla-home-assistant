"""Constants for the TalkToTesla Home Assistant integration."""

from __future__ import annotations

DOMAIN = "talktotesla"
DEFAULT_API_BASE = "https://api.t-2-t.link"
CLIENT_ID = "talktotesla-ha"
SCAN_INTERVAL_SECONDS = 600
CONF_API_BASE = "api_base"
CONF_PIN = "pin"
OAUTH_AUTHORIZE_PATH = "/ha/oauth/authorize"
OAUTH_TOKEN_PATH = "/ha/oauth/token"
PIN_SERVICES = frozenset({"unlock", "trunk", "frunk"})
