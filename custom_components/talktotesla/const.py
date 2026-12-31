"""Constants for the TalkToTesla Home Assistant integration."""

from __future__ import annotations

import os

DOMAIN = "talktotesla"
DEFAULT_API_BASE = (
    os.environ.get("TALKTOTESLA_API_BASE", "https://api.t-2-t.link").rstrip("/")
)
# Dev1 fake-account linking only. Leave unset for a normal install.
OAUTH_MOCK = os.environ.get("TALKTOTESLA_OAUTH_MOCK", "").strip() == "1"
CLIENT_ID = "talktotesla-ha"
SCAN_INTERVAL_SECONDS = 600
PIN_REFRESH_SECONDS = 60
CONF_API_BASE = "api_base"
CONF_PIN = "pin"
OAUTH_AUTHORIZE_PATH = "/ha/oauth/authorize"
OAUTH_TOKEN_PATH = "/ha/oauth/token"
PIN_SETTINGS_PATH = "/fleet/pin"
PIN_CODE_FORMAT = r"^\d{4}$"
PIN_HEADER = "X-TalkToTesla-Pin"

# Commands talktotesla.command may send. Anything else must not become an API path.
SUPPORTED_COMMANDS = (
    "lock",
    "unlock",
    "wake",
    "climate_start",
    "climate_stop",
    "climate_temp",
    "charge_start",
    "charge_stop",
    "trunk",
    "trunk_open",
    "trunk_close",
    "frunk",
    "frunk_open",
    "frunk_close",
    "fart",
)

# Fleet actions and the backend PIN service they belong to.
ACTION_PIN_SERVICE = {
    "lock": "lock",
    "unlock": "unlock",
    "climate_start": "climate_start",
    "climate_stop": "climate_stop",
    "charge_start": "charge_start",
    "charge_stop": "charge_stop",
    "trunk": "trunk",
    "trunk_open": "trunk",
    "trunk_close": "trunk",
    "frunk": "frunk",
    "frunk_open": "frunk",
    "frunk_close": "frunk",
    "fart": "fart",
}
