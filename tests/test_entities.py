"""Test TalkToTesla entities and cover commands."""

from __future__ import annotations

from homeassistant.components.cover import CoverEntityFeature
from homeassistant.const import ATTR_ENTITY_ID, STATE_OFF, STATE_ON
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ServiceNotSupported
from pytest_homeassistant.common import MockConfigEntry

from tests.conftest import VIN, command_posts


async def _setup(
    hass: HomeAssistant, mock_config_entry: MockConfigEntry, mock_fleet
) -> None:
    mock_config_entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(mock_config_entry.entry_id)
    await hass.async_block_till_done()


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

    asleep_online = hass.states.get("binary_sensor.mock_model_y_online")
    assert asleep_online is not None and asleep_online.state == STATE_OFF


async def test_cover_open_sends_open_commands_and_frunk_has_no_close(
    hass: HomeAssistant,
    mock_config_entry: MockConfigEntry,
    mock_fleet,
) -> None:
    """Open boot and frunk with distinct commands. Neither cover can close."""
    await _setup(hass, mock_config_entry, mock_fleet)

    boot = hass.states.get("cover.mock_model_3_boot")
    frunk = hass.states.get("cover.mock_model_3_frunk")
    assert boot is not None and frunk is not None
    assert boot.attributes["supported_features"] == CoverEntityFeature.OPEN
    assert frunk.attributes["supported_features"] == CoverEntityFeature.OPEN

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
    assert f"/fleet/vehicles/{VIN}/trunk/open" in posts
    assert f"/fleet/vehicles/{VIN}/frunk/open" in posts

    before = list(command_posts(mock_fleet, VIN))
    for entity_id in ("cover.mock_model_3_boot", "cover.mock_model_3_frunk"):
        try:
            await hass.services.async_call(
                "cover",
                "close_cover",
                {ATTR_ENTITY_ID: entity_id},
                blocking=True,
            )
        except ServiceNotSupported:
            pass
        else:
            raise AssertionError(f"{entity_id} should not support close")
    after = command_posts(mock_fleet, VIN)
    assert after == before
    assert f"/fleet/vehicles/{VIN}/trunk/close" not in after
    assert f"/fleet/vehicles/{VIN}/frunk/close" not in after
    assert f"/fleet/vehicles/{VIN}/trunk" not in after
    assert f"/fleet/vehicles/{VIN}/frunk" not in after
