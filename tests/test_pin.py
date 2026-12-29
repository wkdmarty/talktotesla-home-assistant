"""PIN prompts follow the backend map and never persist the PIN."""

from __future__ import annotations

import logging

import pytest

from homeassistant.const import ATTR_ENTITY_ID
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from pytest_homeassistant.common import MockConfigEntry

from custom_components.talktotesla.const import DEFAULT_API_BASE
from tests.conftest import VIN, command_posts

PIN_MAP = {
    "lock": False,
    "unlock": True,
    "climate_start": True,
    "climate_stop": False,
    "charge_start": False,
    "charge_stop": False,
    "trunk": True,
    "frunk": True,
    "fart": False,
}


async def _setup(hass: HomeAssistant, entry: MockConfigEntry) -> None:
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()


def _require_pins(mock_fleet) -> None:
    mock_fleet.pin_commands = dict(PIN_MAP)


def _pin_header(mock_fleet, path: str) -> str | None:
    for method, url, _data, headers in mock_fleet.mock_calls:
        if method.lower() == "post" and str(url).endswith(path):
            return (headers or {}).get("X-TalkToTesla-Pin")
    return None


def _pin_body(mock_fleet, path: str) -> str | None:
    for method, url, data, _headers in mock_fleet.mock_calls:
        if method.lower() == "post" and str(url).endswith(path):
            if isinstance(data, dict):
                return data.get("pin")
            return None
    return None


async def test_unlock_prompts_when_backend_requires_pin(
    hass: HomeAssistant,
    mock_config_entry: MockConfigEntry,
    mock_fleet,
) -> None:
    """Unlock asks for a code only on the PIN entity, and lock does not."""
    _require_pins(mock_fleet)
    await _setup(hass, mock_config_entry)

    lock = hass.states.get("lock.mock_model_3_lock")
    unlock_pin = hass.states.get("lock.mock_model_3_unlock_pin")
    assert lock is not None
    assert "code_format" not in lock.attributes
    assert unlock_pin is not None
    assert unlock_pin.attributes["code_format"] == r"^\d{4}$"

    with pytest.raises(HomeAssistantError, match="PIN"):
        await hass.services.async_call(
            "lock",
            "unlock",
            {ATTR_ENTITY_ID: "lock.mock_model_3_lock"},
            blocking=True,
        )
    assert command_posts(mock_fleet, VIN) == []

    await hass.services.async_call(
        "lock",
        "lock",
        {ATTR_ENTITY_ID: "lock.mock_model_3_lock"},
        blocking=True,
    )
    assert command_posts(mock_fleet, VIN) == [f"/fleet/vehicles/{VIN}/lock"]
    assert _pin_header(mock_fleet, f"/fleet/vehicles/{VIN}/lock") in {None, ""}


async def test_unlock_with_pin_sends_header_and_wrong_pin_is_clear(
    hass: HomeAssistant,
    mock_config_entry: MockConfigEntry,
    mock_fleet,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """A correct PIN is sent for that call. A wrong PIN becomes a clear error."""
    _require_pins(mock_fleet)
    mock_fleet.unlock_error = {
        "error": "pin_incorrect",
        "detail": "That PIN is incorrect.",
    }
    await _setup(hass, mock_config_entry)
    caplog.set_level(logging.DEBUG)

    with pytest.raises(HomeAssistantError, match="incorrect"):
        await hass.services.async_call(
            "lock",
            "unlock",
            {ATTR_ENTITY_ID: "lock.mock_model_3_unlock_pin", "code": "0000"},
            blocking=True,
        )
    assert "0000" not in caplog.text
    assert "pin" not in mock_config_entry.options
    assert "pin" not in mock_config_entry.data

    mock_fleet.mock_calls.clear()
    mock_fleet.unlock_error = None
    await hass.services.async_call(
        "lock",
        "unlock",
        {ATTR_ENTITY_ID: "lock.mock_model_3_unlock_pin", "code": "1234"},
        blocking=True,
    )
    assert _pin_header(mock_fleet, f"/fleet/vehicles/{VIN}/unlock") == "1234"
    assert _pin_body(mock_fleet, f"/fleet/vehicles/{VIN}/unlock") == "1234"
    assert "1234" not in caplog.text


async def test_pin_off_does_not_prompt_or_send_pin(
    hass: HomeAssistant,
    mock_config_entry: MockConfigEntry,
    mock_fleet,
) -> None:
    """When the backend turns the PIN requirement off, unlock needs no code."""
    await _setup(hass, mock_config_entry)
    lock = hass.states.get("lock.mock_model_3_lock")
    assert lock is not None
    assert "code_format" not in lock.attributes
    assert hass.states.get("lock.mock_model_3_unlock_pin") is None

    await hass.services.async_call(
        "lock",
        "unlock",
        {ATTR_ENTITY_ID: "lock.mock_model_3_lock"},
        blocking=True,
    )
    assert command_posts(mock_fleet, VIN) == [f"/fleet/vehicles/{VIN}/unlock"]
    assert _pin_header(mock_fleet, f"/fleet/vehicles/{VIN}/unlock") in {None, ""}


async def test_boot_pin_entity_prompts_and_cover_does_not_command(
    hass: HomeAssistant,
    mock_config_entry: MockConfigEntry,
    mock_fleet,
) -> None:
    """Boot open goes through the PIN lock and still posts the guarded path."""
    _require_pins(mock_fleet)
    await _setup(hass, mock_config_entry)

    boot_pin = hass.states.get("lock.mock_model_3_boot_pin")
    assert boot_pin is not None
    assert boot_pin.attributes["code_format"] == r"^\d{4}$"
    boot = hass.states.get("cover.mock_model_3_boot")
    assert boot is not None
    assert boot.attributes["supported_features"] == 0

    with pytest.raises(HomeAssistantError, match="code"):
        await hass.services.async_call(
            "lock",
            "unlock",
            {ATTR_ENTITY_ID: "lock.mock_model_3_boot_pin"},
            blocking=True,
        )
    assert command_posts(mock_fleet, VIN) == []

    await hass.services.async_call(
        "lock",
        "unlock",
        {ATTR_ENTITY_ID: "lock.mock_model_3_boot_pin", "code": "1234"},
        blocking=True,
    )
    posts = command_posts(mock_fleet, VIN)
    assert posts == [f"/fleet/vehicles/{VIN}/trunk/open"]
    assert f"/fleet/vehicles/{VIN}/trunk" not in posts
    assert _pin_header(mock_fleet, f"/fleet/vehicles/{VIN}/trunk/open") == "1234"


async def test_pin_not_set_tells_user_to_set_one(
    hass: HomeAssistant,
    mock_config_entry: MockConfigEntry,
    mock_fleet,
) -> None:
    """A PIN-required command is refused when the account has no PIN."""
    _require_pins(mock_fleet)
    mock_fleet.pin_set = False
    await _setup(hass, mock_config_entry)

    with pytest.raises(HomeAssistantError, match="Set a PIN in TalkToTesla"):
        await hass.services.async_call(
            "lock",
            "unlock",
            {ATTR_ENTITY_ID: "lock.mock_model_3_unlock_pin", "code": "2468"},
            blocking=True,
        )
    assert command_posts(mock_fleet, VIN) == []


async def test_climate_pin_entity_appears_for_required_start(
    hass: HomeAssistant,
    mock_config_entry: MockConfigEntry,
    mock_fleet,
) -> None:
    """Climate start asks on the PIN lock. Climate stop does not need a PIN."""
    _require_pins(mock_fleet)
    await _setup(hass, mock_config_entry)
    climate_pin = hass.states.get("lock.mock_model_3_climate_pin")
    assert climate_pin is not None
    assert climate_pin.attributes["code_format"] == r"^\d{4}$"

    with pytest.raises(HomeAssistantError, match="Climate PIN"):
        await hass.services.async_call(
            "climate",
            "turn_on",
            {ATTR_ENTITY_ID: "climate.mock_model_3_climate"},
            blocking=True,
        )

    await hass.services.async_call(
        "lock",
        "unlock",
        {ATTR_ENTITY_ID: "lock.mock_model_3_climate_pin", "code": "1234"},
        blocking=True,
    )
    assert f"/fleet/vehicles/{VIN}/climate/start" in command_posts(mock_fleet, VIN)
    assert _pin_header(mock_fleet, f"/fleet/vehicles/{VIN}/climate/start") == "1234"

    mock_fleet.mock_calls.clear()
    await hass.services.async_call(
        "climate",
        "turn_off",
        {ATTR_ENTITY_ID: "climate.mock_model_3_climate"},
        blocking=True,
    )
    assert command_posts(mock_fleet, VIN) == [f"/fleet/vehicles/{VIN}/climate/stop"]
    assert _pin_header(mock_fleet, f"/fleet/vehicles/{VIN}/climate/stop") in {None, ""}
