"""Test the TalkToTesla OAuth config flow and options flow."""

from __future__ import annotations

from urllib.parse import parse_qs, urlparse

import pytest

from homeassistant.config_entries import SOURCE_USER
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.helpers import config_entry_oauth2_flow
from pytest_homeassistant.common import MockConfigEntry
from pytest_homeassistant.typing import ClientSessionGenerator

from custom_components.talktotesla.const import CLIENT_ID, DEFAULT_API_BASE, DOMAIN


async def test_full_oauth_flow(
    hass: HomeAssistant,
    hass_client_no_auth: ClientSessionGenerator,
    mock_fleet,
    current_request_with_host,
    mock_setup_entry,
) -> None:
    """Complete account linking with a mocked token endpoint."""
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_USER}
    )
    assert result["type"] is FlowResultType.EXTERNAL_STEP, result
    parsed = urlparse(result["url"])
    query = parse_qs(parsed.query)
    assert parsed.path == "/ha/oauth/authorize"
    assert query["client_id"] == [CLIENT_ID]
    assert query["code_challenge_method"] == ["S256"]
    assert query["code_challenge"][0]
    assert "client_secret" not in query
    assert "mock" not in query

    state = config_entry_oauth2_flow._encode_jwt(  # noqa: SLF001
        hass,
        {
            "flow_id": result["flow_id"],
            "redirect_uri": "https://example.com/auth/external/callback",
        },
    )
    client = await hass_client_no_auth()
    resp = await client.get(f"/auth/external/callback?code=abcd&state={state}")
    assert resp.status == 200

    result = await hass.config_entries.flow.async_configure(result["flow_id"])
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["title"] == "TalkToTesla"
    assert result["result"].unique_id == DOMAIN
    assert result["data"]["token"]["access_token"] == "ttt_test_access"
    assert mock_setup_entry.called

    token_posts = [
        call
        for call in mock_fleet.mock_calls
        if call[0].lower() == "post" and str(call[1]).startswith(f"{DEFAULT_API_BASE}/ha/oauth/token")
    ]
    assert token_posts
    body = token_posts[0][2]
    if isinstance(body, bytes):
        body = body.decode()
    body_text = str(body)
    assert "grant_type" in body_text
    assert "code_verifier" in body_text


async def test_duplicate_account_aborts(
    hass: HomeAssistant,
    mock_config_entry: MockConfigEntry,
    current_request_with_host,
) -> None:
    """Abort a second setup of the same TalkToTesla account."""
    mock_config_entry.add_to_hass(hass)
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_USER}
    )
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] in {"single_instance_allowed", "already_configured"}


async def test_stored_pin_is_removed_and_options_do_not_save_one(
    hass: HomeAssistant,
    mock_config_entry: MockConfigEntry,
    mock_fleet,
) -> None:
    """A PIN left by an older version is deleted and is not offered again."""
    mock_config_entry.add_to_hass(hass)
    hass.config_entries.async_update_entry(
        mock_config_entry, options={"pin": "1234"}, data={**mock_config_entry.data, "pin": "1234"}
    )
    assert await hass.config_entries.async_setup(mock_config_entry.entry_id)
    await hass.async_block_till_done()

    assert "pin" not in mock_config_entry.options
    assert "pin" not in mock_config_entry.data
    with pytest.raises(Exception):
        await hass.config_entries.options.async_init(mock_config_entry.entry_id)
