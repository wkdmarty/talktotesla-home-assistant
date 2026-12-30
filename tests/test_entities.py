"""Test TalkToTesla entities and cover commands."""

from __future__ import annotations

import pytest

from homeassistant.components.cover import CoverEntityFeature
from homeassistant.const import ATTR_ENTITY_ID, STATE_OFF, STATE_ON
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError, ServiceNotSupported
from homeassistant.helpers import device_registry as dr
from pytest_homeassistant.common import MockConfigEntry

from custom_components.talktotesla.const import DEFAULT_API_BASE, DOMAIN
from tests.conftest import VIN, VIN_ASLEEP, command_posts, register_pin_settings


async def _setup(
    hass: HomeAssistant, mock_config_entry: MockConfigEntry, mock_fleet
) -> None:
    mock_config_entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(mock_config_entry.entry_id)
    await hass.async_block_till_done()


def _mock_cover_result(mock_fleet, action: str, payload: dict) -> None:
    """Override one cover command response."""
    mock_fleet.post(
        f"{DEFAULT_API_BASE}/fleet/vehicles/{VIN}/{action}",
        json=payload,
    )


async def test_platforms_load_without_errors(
    hass: HomeAssistant,
    mock_config_entry: MockConfigEntry,
    mock_fleet,
) -> None:
    """Every platform creates its entities for an online car."""
    await _setup(hass, mock_config_entry, mock_fleet)

    lock = hass.states.get("lock.mock_model_3_doors")
    assert lock is not None
    assert lock.attributes["friendly_name"] == "Mock Model 3 Doors"
    climate = hass.states.get("climate.mock_model_3_climate")
    boot = hass.states.get("cover.mock_model_3_boot")
    frunk = hass.states.get("cover.mock_model_3_frunk")
    battery = hass.states.get("sensor.mock_model_3_battery")
    range_sensor = hass.states.get("sensor.mock_model_3_range")
    charging = hass.states.get("sensor.mock_model_3_charging")
    online = hass.states.get("binary_sensor.mock_model_3_online")
    wake = hass.states.get("button.mock_model_3_wake")

    assert lock.state == "locked"
    assert lock.attributes["friendly_name"] == "Mock Model 3 Doors"
    assert climate is not None and climate.state == "off"
    assert boot is not None and boot.state == "closed"
    assert frunk is not None and frunk.state == "closed"
    assert battery is not None and battery.state == "72"
    assert range_sensor is not None
    assert charging is not None and charging.state == "Disconnected"
    assert online is not None and online.state == STATE_ON
    assert wake is not None
    assert boot.attributes["supported_features"] == (
        CoverEntityFeature.OPEN | CoverEntityFeature.CLOSE
    )
    assert frunk.attributes["supported_features"] == CoverEntityFeature.OPEN

    asleep_online = hass.states.get("binary_sensor.mock_model_y_online")
    assert asleep_online is not None and asleep_online.state == STATE_OFF

    devices = dr.async_get(hass)
    for vin in (VIN, VIN_ASLEEP):
        device = devices.async_get_device_by_identifier(
            (DOMAIN, vin), mock_config_entry.entry_id
        )
        assert device is not None
        assert device.manufacturer == "Tesla (via TalkToTesla)"


async def test_cover_open_posts_guarded_paths_and_frunk_has_no_close(
    hass: HomeAssistant,
    mock_config_entry: MockConfigEntry,
    mock_fleet,
) -> None:
    """Open posts /trunk/open and /frunk/open. Frunk still has no close."""
    await _setup(hass, mock_config_entry, mock_fleet)

    await hass.services.async_call(
        "cover",
        "open_cover",
        {ATTR_ENTITY_ID: "cover.mock_model_3_boot"},
        blocking=True,
    )
    await hass.services.async_call(
        "cover",
        "open_cover",
        {ATTR_ENTITY_ID: "cover.mock_model_3_frunk"},
        blocking=True,
    )
    posts = command_posts(mock_fleet, VIN)
    assert posts.count(f"/fleet/vehicles/{VIN}/trunk/open") == 1
    assert posts.count(f"/fleet/vehicles/{VIN}/frunk/open") == 1
    assert f"/fleet/vehicles/{VIN}/trunk" not in posts
    assert f"/fleet/vehicles/{VIN}/frunk" not in posts

    before = list(command_posts(mock_fleet, VIN))
    with pytest.raises(ServiceNotSupported):
        await hass.services.async_call(
            "cover",
            "close_cover",
            {ATTR_ENTITY_ID: "cover.mock_model_3_frunk"},
            blocking=True,
        )
    assert command_posts(mock_fleet, VIN) == before


async def test_boot_close_posts_trunk_close_and_reads_result(
    hass: HomeAssistant,
    mock_config_entry: MockConfigEntry,
    mock_fleet,
) -> None:
    """Close always posts /trunk/close. The backend result decides success."""
    await _setup(hass, mock_config_entry, mock_fleet)

    await hass.services.async_call(
        "cover",
        "close_cover",
        {ATTR_ENTITY_ID: "cover.mock_model_3_boot"},
        blocking=True,
    )
    posts = command_posts(mock_fleet, VIN)
    assert posts.count(f"/fleet/vehicles/{VIN}/trunk/close") == 1
    assert f"/fleet/vehicles/{VIN}/trunk" not in posts
    assert f"/fleet/vehicles/{VIN}/trunk/open" not in posts


@pytest.mark.parametrize(
    ("result", "match"),
    [
        ("already_closed", "already closed"),
        ("already_open", "already open"),
        ("unsupported", "cannot be closed remotely"),
        ("state_unknown", "could not read"),
    ],
)
async def test_boot_close_maps_backend_results_to_errors(
    hass: HomeAssistant,
    mock_config_entry: MockConfigEntry,
    mock_fleet,
    result: str,
    match: str,
) -> None:
    """Non-sent close results become HomeAssistantError after the command is posted."""
    await _setup(hass, mock_config_entry, mock_fleet)
    mock_fleet.clear_requests()
    register_pin_settings(mock_fleet)
    _mock_cover_result(
        mock_fleet,
        "trunk/close",
        {"vin": VIN, "action": "trunk_close", "ok": result.startswith("already"), "result": result},
    )

    with pytest.raises(HomeAssistantError, match=match):
        await hass.services.async_call(
            "cover",
            "close_cover",
            {ATTR_ENTITY_ID: "cover.mock_model_3_boot"},
            blocking=True,
        )
    posts = command_posts(mock_fleet, VIN)
    assert posts == [f"/fleet/vehicles/{VIN}/trunk/close"]


async def test_boot_open_already_open_raises_after_posting(
    hass: HomeAssistant,
    mock_config_entry: MockConfigEntry,
    mock_fleet,
) -> None:
    """Open still posts to the backend, then reports already open."""
    await _setup(hass, mock_config_entry, mock_fleet)
    mock_fleet.clear_requests()
    register_pin_settings(mock_fleet)
    _mock_cover_result(
        mock_fleet,
        "trunk/open",
        {"vin": VIN, "action": "trunk_open", "ok": True, "result": "already_open"},
    )

    with pytest.raises(HomeAssistantError, match="already open"):
        await hass.services.async_call(
            "cover",
            "open_cover",
            {ATTR_ENTITY_ID: "cover.mock_model_3_boot"},
            blocking=True,
        )
    assert command_posts(mock_fleet, VIN) == [f"/fleet/vehicles/{VIN}/trunk/open"]


async def test_cover_command_without_result_is_not_success(
    hass: HomeAssistant,
    mock_config_entry: MockConfigEntry,
    mock_fleet,
) -> None:
    """An old backend response with no result is treated as failed, not success."""
    await _setup(hass, mock_config_entry, mock_fleet)
    mock_fleet.clear_requests()
    register_pin_settings(mock_fleet)
    _mock_cover_result(
        mock_fleet,
        "trunk/close",
        {"vin": VIN, "action": "trunk_close", "ok": True},
    )

    with pytest.raises(HomeAssistantError, match="did not confirm"):
        await hass.services.async_call(
            "cover",
            "close_cover",
            {ATTR_ENTITY_ID: "cover.mock_model_3_boot"},
            blocking=True,
        )
    posts = command_posts(mock_fleet, VIN)
    assert posts == [f"/fleet/vehicles/{VIN}/trunk/close"]
    assert f"/fleet/vehicles/{VIN}/trunk" not in posts
