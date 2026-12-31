"""Shared fixtures for TalkToTesla integration tests."""

from __future__ import annotations

import time
from typing import Any
from unittest.mock import patch

import pytest
from pytest_homeassistant.common import MockConfigEntry
from pytest_homeassistant.test_util.aiohttp import (
    AiohttpClientMocker,
    AiohttpClientMockResponse,
)
from yarl import URL

from custom_components.talktotesla.const import (
    CLIENT_ID,
    DEFAULT_API_BASE,
    DOMAIN,
    OAUTH_TOKEN_PATH,
)

VIN = "5YJ3E7EAXPF000001"
VIN_ASLEEP = "5YJYGDEE0LF000002"

VEHICLES = [
    {"vin": VIN, "display_name": "Mock Model 3", "state": "online"},
    {"vin": VIN_ASLEEP, "display_name": "Mock Model Y", "state": "asleep"},
]

ONLINE_SUMMARY = {
    "vin": VIN,
    "display_name": "Mock Model 3",
    "state": "online",
    "charge_state": {
        "battery_level": 72,
        "battery_range": 210.5,
        "charging_state": "Disconnected",
    },
    "climate_state": {
        "inside_temp": 21.0,
        "driver_temp_setting": 20.5,
        "is_climate_on": False,
    },
    "vehicle_state": {
        "locked": True,
        "rt": 0,
        "ft": 0,
    },
}


@pytest.fixture
def mock_token() -> dict[str, Any]:
    """Return a still-valid OAuth token."""
    return {
        "access_token": "ttt_test_access",
        "refresh_token": "ha_rt_test_refresh",
        "token_type": "Bearer",
        "expires_in": 3600,
        "expires_at": time.time() + 3600,
    }


@pytest.fixture
def mock_config_entry(mock_token: dict[str, Any]) -> MockConfigEntry:
    """Return a config entry that can load the integration."""
    return MockConfigEntry(
        domain=DOMAIN,
        title="TalkToTesla",
        unique_id=DOMAIN,
        data={
            "auth_implementation": DOMAIN,
            "token": mock_token,
        },
    )


def register_pin_settings(aioclient_mock: AiohttpClientMocker) -> None:
    """Mock GET /fleet/pin from the mutable maps on the client mocker."""

    async def _pin_settings(method, url, data):
        _ = method, data
        if aioclient_mock.pin_status == 404:
            return AiohttpClientMockResponse(
                "get",
                URL(url),
                status=404,
                json={"error": "not_found"},
            )
        return AiohttpClientMockResponse(
            "get",
            URL(url),
            json={
                "pin_set": aioclient_mock.pin_set,
                "pin_locked": False,
                "services": dict(aioclient_mock.pin_commands),
                "commands": dict(aioclient_mock.pin_commands),
            },
        )

    aioclient_mock.get(f"{DEFAULT_API_BASE}/fleet/pin", side_effect=_pin_settings)


@pytest.fixture
def mock_fleet(aioclient_mock: AiohttpClientMocker) -> AiohttpClientMocker:
    """Mock the TalkToTesla fleet and token endpoints."""
    aioclient_mock.pin_commands = {
        "lock": False,
        "unlock": False,
        "climate_start": False,
        "climate_stop": False,
        "charge_start": False,
        "charge_stop": False,
        "trunk": False,
        "frunk": False,
        "fart": False,
    }
    aioclient_mock.unlock_error = None
    aioclient_mock.unlock_requires_pin = False
    aioclient_mock.pin_set = True
    aioclient_mock.pin_status = 200
    register_pin_settings(aioclient_mock)

    async def _unlock(method, url, data):
        _ = method
        pin = data.get("pin") if isinstance(data, dict) else None
        if aioclient_mock.unlock_error:
            return AiohttpClientMockResponse(
                "post",
                URL(url),
                status=403,
                json=aioclient_mock.unlock_error,
            )
        if aioclient_mock.unlock_requires_pin and not pin:
            return AiohttpClientMockResponse(
                "post",
                URL(url),
                status=403,
                json={"error": "pin_required"},
            )
        return AiohttpClientMockResponse(
            "post",
            URL(url),
            json={"vin": VIN, "action": "unlock", "ok": True},
        )

    aioclient_mock.get(
        f"{DEFAULT_API_BASE}/fleet/vehicles",
        json={"vehicles": VEHICLES, "mock": True},
    )
    aioclient_mock.get(
        f"{DEFAULT_API_BASE}/fleet/vehicles/{VIN}",
        json={"vehicle": ONLINE_SUMMARY, "mock": True},
    )
    aioclient_mock.get(
        f"{DEFAULT_API_BASE}/fleet/vehicles/{VIN_ASLEEP}",
        json={
            "vehicle": {
                "vin": VIN_ASLEEP,
                "display_name": "Mock Model Y",
                "state": "asleep",
            },
            "mock": True,
        },
    )
    for vin in (VIN, VIN_ASLEEP):
        for action in (
            "lock",
            "unlock",
            "wake",
            "climate/start",
            "climate/stop",
            "climate/temp",
            "charge/start",
            "charge/stop",
            "fart",
            "trunk/open",
            "trunk/close",
            "frunk/open",
            "trunk",
            "frunk",
        ):
            payload = {"vin": vin, "action": action.replace("/", "_"), "ok": True}
            if action in {"trunk/open", "trunk/close", "frunk/open"}:
                payload["result"] = "sent"
            if action == "unlock" and vin == VIN:
                aioclient_mock.post(
                    f"{DEFAULT_API_BASE}/fleet/vehicles/{vin}/{action}",
                    side_effect=_unlock,
                )
                continue
            aioclient_mock.post(
                f"{DEFAULT_API_BASE}/fleet/vehicles/{vin}/{action}",
                json=payload,
            )
    aioclient_mock.post(
        f"{DEFAULT_API_BASE}{OAUTH_TOKEN_PATH}",
        json={
            "access_token": "ttt_test_access",
            "refresh_token": "ha_rt_test_refresh",
            "token_type": "Bearer",
            "expires_in": 3600,
        },
    )
    return aioclient_mock


@pytest.fixture
def mock_setup_entry() -> Generator[Any]:
    """Skip platform setup during config-flow-only tests."""
    with patch(
        "custom_components.talktotesla.async_setup_entry", return_value=True
    ) as mock_setup:
        yield mock_setup


def command_posts(aioclient_mock: AiohttpClientMocker, vin: str) -> list[str]:
    """Return fleet command paths posted for a VIN."""
    prefix = f"{DEFAULT_API_BASE}/fleet/vehicles/{vin}/"
    paths: list[str] = []
    for method, url, *_rest in aioclient_mock.mock_calls:
        if method.lower() != "post":
            continue
        url_str = str(url)
        if url_str.startswith(prefix):
            paths.append(url_str[len(DEFAULT_API_BASE) :])
    return paths
