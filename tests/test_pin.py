"""PIN prompts follow the backend map and never persist the PIN."""

from __future__ import annotations

import logging

import pytest
import voluptuous as vol

from homeassistant.const import ATTR_ENTITY_ID
from homeassistant.core import Context, HomeAssistant
from homeassistant.exceptions import HomeAssistantError, Unauthorized
from homeassistant.helpers import entity_registry as er
from pytest_homeassistant.common import MockConfigEntry

from custom_components.talktotesla.const import DEFAULT_API_BASE, DOMAIN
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

    lock = hass.states.get("lock.mock_model_3_doors")
    unlock_pin = hass.states.get("lock.mock_model_3_unlock_doors_pin")
    assert lock is not None
    assert lock.attributes["friendly_name"] == "Mock Model 3 Doors"
    assert (
        er.async_get(hass).async_get_entity_id("lock", DOMAIN, f"{VIN}_lock")
        == "lock.mock_model_3_doors"
    )
    assert "code_format" not in lock.attributes
    assert unlock_pin is not None
    assert unlock_pin.attributes["friendly_name"] == "Mock Model 3 Unlock doors PIN"
    assert unlock_pin.attributes["code_format"] == r"^\d{4}$"

    with pytest.raises(HomeAssistantError, match="PIN"):
        await hass.services.async_call(
            "lock",
            "unlock",
            {ATTR_ENTITY_ID: "lock.mock_model_3_doors"},
            blocking=True,
        )
    assert command_posts(mock_fleet, VIN) == []

    await hass.services.async_call(
        "lock",
        "lock",
        {ATTR_ENTITY_ID: "lock.mock_model_3_doors"},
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
            {ATTR_ENTITY_ID: "lock.mock_model_3_unlock_doors_pin", "code": "0000"},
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
        {ATTR_ENTITY_ID: "lock.mock_model_3_unlock_doors_pin", "code": "1234"},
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
    lock = hass.states.get("lock.mock_model_3_doors")
    assert lock is not None
    assert "code_format" not in lock.attributes
    unlock_pin = hass.states.get("lock.mock_model_3_unlock_doors_pin")
    assert unlock_pin is not None and unlock_pin.state == "unavailable"

    await hass.services.async_call(
        "lock",
        "unlock",
        {ATTR_ENTITY_ID: "lock.mock_model_3_doors"},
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
            {ATTR_ENTITY_ID: "lock.mock_model_3_unlock_doors_pin", "code": "2468"},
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


def _pin_gets(mock_fleet) -> int:
    """Count PIN-map reads."""
    return sum(
        1
        for method, url, *_rest in mock_fleet.mock_calls
        if method.lower() == "get" and str(url).endswith("/fleet/pin")
    )


async def test_command_force_refreshes_pin_map(
    hass: HomeAssistant,
    mock_config_entry: MockConfigEntry,
    mock_fleet,
) -> None:
    """Every command re-reads the PIN map before deciding whether a PIN is needed."""
    _require_pins(mock_fleet)
    await _setup(hass, mock_config_entry)
    before = _pin_gets(mock_fleet)

    await hass.services.async_call(
        "lock",
        "lock",
        {ATTR_ENTITY_ID: "lock.mock_model_3_doors"},
        blocking=True,
    )
    assert _pin_gets(mock_fleet) > before


async def test_unlock_pin_flip_both_directions_without_restart(
    hass: HomeAssistant,
    mock_config_entry: MockConfigEntry,
    mock_fleet,
) -> None:
    """Turning unlock PIN off removes the keypad and lets Doors unlock with no code."""
    _require_pins(mock_fleet)
    await _setup(hass, mock_config_entry)
    assert hass.states.get("lock.mock_model_3_unlock_doors_pin") is not None

    mock_fleet.pin_commands["unlock"] = False
    await hass.services.async_call(
        "lock",
        "unlock",
        {ATTR_ENTITY_ID: "lock.mock_model_3_doors"},
        blocking=True,
    )
    await hass.async_block_till_done()
    assert command_posts(mock_fleet, VIN) == [f"/fleet/vehicles/{VIN}/unlock"]
    keypad = hass.states.get("lock.mock_model_3_unlock_doors_pin")
    assert keypad is not None and keypad.state == "unavailable"
    assert er.async_get(hass).async_get("lock.mock_model_3_unlock_doors_pin") is not None

    mock_fleet.pin_commands["unlock"] = True
    await hass.services.async_call(
        "lock",
        "lock",
        {ATTR_ENTITY_ID: "lock.mock_model_3_doors"},
        blocking=True,
    )
    await hass.async_block_till_done()
    restored = hass.states.get("lock.mock_model_3_unlock_doors_pin")
    assert restored is not None
    assert restored.state != "unavailable"
    assert restored.attributes["friendly_name"] == "Mock Model 3 Unlock doors PIN"


async def test_unlock_after_pin_returns_restores_keypad_immediately(
    hass: HomeAssistant,
    mock_config_entry: MockConfigEntry,
    mock_fleet,
) -> None:
    """Pressing Unlock after PIN comes back refuses and restores the keypad at once."""
    _require_pins(mock_fleet)
    await _setup(hass, mock_config_entry)
    keypad = hass.states.get("lock.mock_model_3_unlock_doors_pin")
    assert keypad is not None
    assert keypad.state != "unavailable"

    mock_fleet.pin_commands["unlock"] = False
    await hass.services.async_call(
        "lock",
        "lock",
        {ATTR_ENTITY_ID: "lock.mock_model_3_doors"},
        blocking=True,
    )
    await hass.async_block_till_done()
    gone = hass.states.get("lock.mock_model_3_unlock_doors_pin")
    assert gone is None or gone.state == "unavailable"

    mock_fleet.pin_commands["unlock"] = True
    with pytest.raises(HomeAssistantError, match="Enter the TalkToTesla PIN to unlock"):
        await hass.services.async_call(
            "lock",
            "unlock",
            {ATTR_ENTITY_ID: "lock.mock_model_3_doors"},
            blocking=True,
        )
    await hass.async_block_till_done()
    assert command_posts(mock_fleet, VIN) == [f"/fleet/vehicles/{VIN}/lock"]
    restored = hass.states.get("lock.mock_model_3_unlock_doors_pin")
    assert restored is not None
    assert restored.state != "unavailable"
    assert restored.attributes.get("code_format") == r"^\d{4}$"


async def test_pin_other_than_four_digits_is_rejected(
    hass: HomeAssistant,
    mock_config_entry: MockConfigEntry,
    mock_fleet,
) -> None:
    """The backend accepts exactly four digits, so another length is not sent."""
    _require_pins(mock_fleet)
    await _setup(hass, mock_config_entry)

    with pytest.raises(HomeAssistantError, match="code"):
        await hass.services.async_call(
            "lock",
            "unlock",
            {ATTR_ENTITY_ID: "lock.mock_model_3_unlock_doors_pin", "code": "123456"},
            blocking=True,
        )
    assert command_posts(mock_fleet, VIN) == []


async def test_unknown_pin_service_gets_a_keypad(
    hass: HomeAssistant,
    mock_config_entry: MockConfigEntry,
    mock_fleet,
) -> None:
    """A future PIN-required service gets a keypad without a hardcoded control."""
    mock_fleet.pin_commands["horn"] = True
    await _setup(hass, mock_config_entry)
    horn = hass.states.get("lock.mock_model_3_horn_pin")
    assert horn is not None
    assert horn.attributes["code_format"] == r"^\d{4}$"


_UNKNOWN_MAP_KEYPADS = (
    "lock.mock_model_3_unlock_doors_pin",
    "lock.mock_model_3_lock_doors_pin",
    "lock.mock_model_3_boot_pin",
    "lock.mock_model_3_frunk_pin",
    "lock.mock_model_3_climate_pin",
    "lock.mock_model_3_charge_pin",
    "lock.mock_model_3_boombox_pin",
)


async def test_unknown_pin_map_keeps_keypads_available(
    hass: HomeAssistant,
    mock_config_entry: MockConfigEntry,
    mock_fleet,
) -> None:
    """Unknown PIN map leaves Doors without a code and keeps the keypads usable."""
    mock_fleet.pin_status = 404
    await _setup(hass, mock_config_entry)

    doors = hass.states.get("lock.mock_model_3_doors")
    assert doors is not None
    assert "code_format" not in doors.attributes

    registry = er.async_get(hass)
    for entity_id in _UNKNOWN_MAP_KEYPADS:
        state = hass.states.get(entity_id)
        assert state is not None, entity_id
        assert state.state != "unavailable", entity_id
        assert state.attributes.get("code_format") == r"^\d{4}$", entity_id
        assert registry.async_get(entity_id) is not None, entity_id

    await hass.services.async_call(
        "lock",
        "unlock",
        {ATTR_ENTITY_ID: "lock.mock_model_3_doors"},
        blocking=True,
    )
    assert command_posts(mock_fleet, VIN) == [f"/fleet/vehicles/{VIN}/unlock"]
    assert _pin_header(mock_fleet, f"/fleet/vehicles/{VIN}/unlock") in {None, ""}


async def test_unknown_pin_map_unlock_pin_required_points_at_keypad(
    hass: HomeAssistant,
    mock_config_entry: MockConfigEntry,
    mock_fleet,
) -> None:
    """Unlock without a PIN on an unknown map tells the user to use the Unlock PIN keypad."""
    mock_fleet.pin_status = 404
    mock_fleet.unlock_requires_pin = True
    await _setup(hass, mock_config_entry)

    with pytest.raises(
        HomeAssistantError,
        match="Enter the TalkToTesla PIN on the Unlock doors PIN keypad entity",
    ):
        await hass.services.async_call(
            "lock",
            "unlock",
            {ATTR_ENTITY_ID: "lock.mock_model_3_doors"},
            blocking=True,
        )
    assert command_posts(mock_fleet, VIN) == [f"/fleet/vehicles/{VIN}/unlock"]

    mock_fleet.mock_calls.clear()
    await hass.services.async_call(
        "lock",
        "unlock",
        {ATTR_ENTITY_ID: "lock.mock_model_3_unlock_doors_pin", "code": "1234"},
        blocking=True,
    )
    assert _pin_header(mock_fleet, f"/fleet/vehicles/{VIN}/unlock") == "1234"
    assert _pin_body(mock_fleet, f"/fleet/vehicles/{VIN}/unlock") == "1234"


async def test_known_pin_off_marks_keypads_unavailable_and_keeps_registry(
    hass: HomeAssistant,
    mock_config_entry: MockConfigEntry,
    mock_fleet,
) -> None:
    """When the map is known and PIN is off, keypads stay registered and unavailable."""
    await _setup(hass, mock_config_entry)
    registry = er.async_get(hass)
    for entity_id in _UNKNOWN_MAP_KEYPADS:
        state = hass.states.get(entity_id)
        assert state is not None, entity_id
        assert state.state == "unavailable", entity_id
        assert registry.async_get(entity_id) is not None, entity_id


async def test_command_service_rejects_unsupported_actions(
    hass: HomeAssistant,
    mock_config_entry: MockConfigEntry,
    mock_fleet,
) -> None:
    """talktotesla.command accepts only the supported command names."""
    await _setup(hass, mock_config_entry)

    await hass.services.async_call(
        "talktotesla",
        "command",
        {"vin": VIN, "action": "unlock"},
        blocking=True,
    )
    assert command_posts(mock_fleet, VIN) == [f"/fleet/vehicles/{VIN}/unlock"]

    with pytest.raises(vol.Invalid):
        await hass.services.async_call(
            "talktotesla",
            "command",
            {"vin": VIN, "action": "../vehicles"},
            blocking=True,
        )
    assert command_posts(mock_fleet, VIN) == [f"/fleet/vehicles/{VIN}/unlock"]


async def test_command_service_is_admin_only(
    hass: HomeAssistant,
    mock_config_entry: MockConfigEntry,
    mock_fleet,
) -> None:
    """A non-admin user cannot call talktotesla.command."""
    await _setup(hass, mock_config_entry)
    await hass.auth.async_create_user("Owner", group_ids=["system-admin"])
    user = await hass.auth.async_create_user(
        "Resident", group_ids=["system-users"]
    )
    assert not user.is_admin

    with pytest.raises(Unauthorized):
        await hass.services.async_call(
            "talktotesla",
            "command",
            {"vin": VIN, "action": "unlock"},
            blocking=True,
            context=Context(user_id=user.id),
        )
    assert command_posts(mock_fleet, VIN) == []


async def test_unknown_pin_map_keeps_a_supplied_pin(
    hass: HomeAssistant,
    mock_config_entry: MockConfigEntry,
    mock_fleet,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """When the PIN map is unknown, Doors needs no code and a supplied PIN is still sent."""
    mock_fleet.pin_status = 404
    await _setup(hass, mock_config_entry)
    doors = hass.states.get("lock.mock_model_3_doors")
    assert doors is not None
    assert "code_format" not in doors.attributes
    keypad = hass.states.get("lock.mock_model_3_unlock_doors_pin")
    assert keypad is not None and keypad.state != "unavailable"
    assert keypad.attributes.get("code_format") == r"^\d{4}$"

    await hass.services.async_call(
        "lock",
        "lock",
        {ATTR_ENTITY_ID: "lock.mock_model_3_doors"},
        blocking=True,
    )
    assert command_posts(mock_fleet, VIN) == [f"/fleet/vehicles/{VIN}/lock"]
    assert _pin_header(mock_fleet, f"/fleet/vehicles/{VIN}/lock") in {None, ""}

    mock_fleet.mock_calls.clear()
    await hass.services.async_call(
        "lock",
        "unlock",
        {ATTR_ENTITY_ID: "lock.mock_model_3_unlock_doors_pin", "code": "1234"},
        blocking=True,
    )
    assert _pin_header(mock_fleet, f"/fleet/vehicles/{VIN}/unlock") == "1234"
    assert _pin_body(mock_fleet, f"/fleet/vehicles/{VIN}/unlock") == "1234"

    mock_fleet.mock_calls.clear()
    await hass.services.async_call(
        "talktotesla",
        "command",
        {"vin": VIN, "action": "unlock", "pin": "1234"},
        blocking=True,
    )
    assert _pin_header(mock_fleet, f"/fleet/vehicles/{VIN}/unlock") == "1234"
    assert _pin_body(mock_fleet, f"/fleet/vehicles/{VIN}/unlock") == "1234"

    coordinator = hass.data["talktotesla"][mock_config_entry.entry_id]["coordinator"]
    await coordinator.async_refresh_pin_settings(force=True)
    await coordinator.async_refresh_pin_settings(force=True)
    assert caplog.text.count("did not return PIN settings") == 1


async def test_pin_keypad_stays_registered_when_pin_endpoint_is_missing(
    hass: HomeAssistant,
    mock_config_entry: MockConfigEntry,
    mock_fleet,
) -> None:
    """A missing PIN endpoint keeps the keypad registry entry."""
    _require_pins(mock_fleet)
    await _setup(hass, mock_config_entry)
    assert er.async_get(hass).async_get("lock.mock_model_3_unlock_doors_pin") is not None

    mock_fleet.pin_status = 404
    coordinator = hass.data["talktotesla"][mock_config_entry.entry_id]["coordinator"]
    await coordinator.async_refresh_pin_settings(force=True)
    await hass.async_block_till_done()
    assert er.async_get(hass).async_get("lock.mock_model_3_unlock_doors_pin") is not None
    keypad = hass.states.get("lock.mock_model_3_unlock_doors_pin")
    assert keypad is not None and keypad.state != "unavailable"
    doors = hass.states.get("lock.mock_model_3_doors")
    assert doors is not None
    assert "code_format" not in doors.attributes
