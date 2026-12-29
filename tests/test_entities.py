"""Test TalkToTesla entities and cover commands."""

from __future__ import annotations

import pytest

from homeassistant.components.cover import CoverEntityFeature
from homeassistant.const import ATTR_ENTITY_ID, STATE_OFF, STATE_ON
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError, ServiceNotSupported
from pytest_homeassistant.common import MockConfigEntry

from custom_components.talktotesla.const import DEFAULT_API_BASE
from tests.conftest import ONLINE_SUMMARY, VIN, command_posts


async def _setup(
    hass: HomeAssistant, mock_config_entry: MockConfigEntry, mock_fleet
) -> None:
    mock_config_entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(mock_config_entry.entry_id)
    await hass.async_block_till_done()


def _set_boot_state(mock_fleet, rt: int | None, *, drop_state: bool = False) -> None:
    """Replace the online vehicle summary used by the next refresh."""
    summary = {
        **ONLINE_SUMMARY,
        "vehicle_state": dict(ONLINE_SUMMARY["vehicle_state"]),
    }
    if drop_state:
        summary.pop("vehicle_state")
    elif rt is None:
        summary["vehicle_state"]["rt"] = None
    else:
        summary["vehicle_state"]["rt"] = rt
    mock_fleet.clear_requests()
    mock_fleet.get(
        f"{DEFAULT_API_BASE}/fleet/vehicles",
        json={
            "vehicles": [
                {"vin": VIN, "display_name": "Mock Model 3", "state": "online"},
            ],
            "mock": True,
        },
    )
    mock_fleet.get(
        f"{DEFAULT_API_BASE}/fleet/vehicles/{VIN}",
        json={"vehicle": summary, "mock": True},
    )
    for action in ("trunk/open", "trunk/close", "frunk/open", "trunk", "frunk"):
        mock_fleet.post(
            f"{DEFAULT_API_BASE}/fleet/vehicles/{VIN}/{action}",
            json={"vin": VIN, "action": action.replace("/", "_"), "ok": True},
        )


async def test_platforms_load_without_errors(
    hass: HomeAssistant,
    mock_config_entry: MockConfigEntry,
    mock_fleet,
) -> None:
    """Every platform creates its entities for an online car."""
    await _setup(hass, mock_config_entry, mock_fleet)

    lock = hass.states.get("lock.mock_model_3_lock")
    climate = hass.states.get("climate.mock_model_3_climate")
    boot = hass.states.get("cover.mock_model_3_boot")
    frunk = hass.states.get("cover.mock_model_3_frunk")
    battery = hass.states.get("sensor.mock_model_3_battery")
    range_sensor = hass.states.get("sensor.mock_model_3_range")
    charging = hass.states.get("sensor.mock_model_3_charging")
    online = hass.states.get("binary_sensor.mock_model_3_online")
    wake = hass.states.get("button.mock_model_3_wake")

    assert lock is not None and lock.state == "locked"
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


async def test_cover_open_sends_open_commands_and_frunk_has_no_close(
    hass: HomeAssistant,
    mock_config_entry: MockConfigEntry,
    mock_fleet,
) -> None:
    """Open boot and frunk when closed. Frunk still has no close."""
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

    before = list(command_posts(mock_fleet, VIN))
    with pytest.raises(ServiceNotSupported):
        await hass.services.async_call(
            "cover",
            "close_cover",
            {ATTR_ENTITY_ID: "cover.mock_model_3_frunk"},
            blocking=True,
        )
    assert command_posts(mock_fleet, VIN) == before


async def test_boot_close_when_open_sends_toggle_once(
    hass: HomeAssistant,
    mock_config_entry: MockConfigEntry,
    mock_fleet,
) -> None:
    """Close the boot only after a refresh shows it is open."""
    await _setup(hass, mock_config_entry, mock_fleet)
    _set_boot_state(mock_fleet, 1)

    await hass.services.async_call(
        "cover",
        "close_cover",
        {ATTR_ENTITY_ID: "cover.mock_model_3_boot"},
        blocking=True,
    )
    posts = command_posts(mock_fleet, VIN)
    assert posts.count(f"/fleet/vehicles/{VIN}/trunk/close") == 1
    assert f"/fleet/vehicles/{VIN}/trunk/open" not in posts


async def test_boot_close_when_closed_or_unknown_sends_nothing(
    hass: HomeAssistant,
    mock_config_entry: MockConfigEntry,
    mock_fleet,
) -> None:
    """Refuse boot close when the refreshed state is closed or unknown."""
    await _setup(hass, mock_config_entry, mock_fleet)

    _set_boot_state(mock_fleet, 0)
    with pytest.raises(HomeAssistantError, match="already closed"):
        await hass.services.async_call(
            "cover",
            "close_cover",
            {ATTR_ENTITY_ID: "cover.mock_model_3_boot"},
            blocking=True,
        )
    assert command_posts(mock_fleet, VIN) == []

    _set_boot_state(mock_fleet, None, drop_state=True)
    with pytest.raises(HomeAssistantError, match="unknown"):
        await hass.services.async_call(
            "cover",
            "close_cover",
            {ATTR_ENTITY_ID: "cover.mock_model_3_boot"},
            blocking=True,
        )
    assert command_posts(mock_fleet, VIN) == []


async def test_boot_open_when_already_open_sends_nothing(
    hass: HomeAssistant,
    mock_config_entry: MockConfigEntry,
    mock_fleet,
) -> None:
    """Refuse boot open when the refreshed state says it is already open."""
    await _setup(hass, mock_config_entry, mock_fleet)
    _set_boot_state(mock_fleet, 1)

    with pytest.raises(HomeAssistantError, match="already open"):
        await hass.services.async_call(
            "cover",
            "open_cover",
            {ATTR_ENTITY_ID: "cover.mock_model_3_boot"},
            blocking=True,
        )
    assert command_posts(mock_fleet, VIN) == []
