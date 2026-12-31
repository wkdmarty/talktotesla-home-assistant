"""Send TalkToTesla commands and map PIN and closure results."""

from __future__ import annotations

from typing import Any

from homeassistant.exceptions import HomeAssistantError

from .api import TalkToTeslaApiError
from .const import ACTION_PIN_SERVICE
from .coordinator import TalkToTeslaCoordinator

_CLOSURE_MESSAGES = {
    "already_open": "The {label} is already open",
    "already_closed": "The {label} is already closed",
    "unsupported": "The {label} cannot be closed remotely",
    "state_unknown": "TalkToTesla could not read the {label} state, so nothing was sent",
}

_PIN_ERRORS = {
    "pin_not_set": "Set a PIN in TalkToTesla before this command can run",
    "pin_required": "Enter the TalkToTesla PIN for this command",
    "pin_incorrect": "That TalkToTesla PIN is incorrect. Nothing was sent to the car",
    "pin_locked": "Too many incorrect PIN attempts. Try again in 15 minutes",
    "rate_limited": "TalkToTesla rate-limited this command. Wait, then try again",
}


def pin_service(action: str) -> str:
    """Return the backend PIN service for a fleet action."""
    key = action.replace("/", "_")
    return ACTION_PIN_SERVICE.get(key, key)


async def async_send_command(
    coordinator: TalkToTeslaCoordinator,
    vin: str,
    action: str,
    *,
    pin: str | None = None,
    body: dict[str, Any] | None = None,
    label: str | None = None,
) -> dict[str, Any]:
    """Send a command, asking for a PIN only when the backend map requires one."""
    await coordinator.async_refresh_pin_settings(force=True)
    code = str(pin or "").strip() or None
    if coordinator.pin_settings_known:
        if coordinator.pin_required(action) and coordinator.pin_set is False:
            raise HomeAssistantError(_PIN_ERRORS["pin_not_set"])
        if coordinator.pin_required(action) and not code:
            name = label or action.replace("_", " ")
            raise HomeAssistantError(f"Enter the TalkToTesla PIN to {name}")
        if not coordinator.pin_required(action):
            code = None
    try:
        payload = await coordinator.client.command(vin, action, body, pin=code)
    except TalkToTeslaApiError as err:
        error = str(err.payload.get("error") or "")
        if error in _PIN_ERRORS:
            map_was_unknown = not coordinator.pin_settings_known
            if error in {"pin_required", "pin_not_set", "pin_locked"}:
                await coordinator.async_refresh_pin_settings(force=True)
            if (
                error == "pin_required"
                and map_was_unknown
                and pin_service(action) == "unlock"
                and not code
            ):
                raise HomeAssistantError(
                    "Use the Unlock doors PIN keypad to enter the TalkToTesla PIN"
                ) from err
            raise HomeAssistantError(_PIN_ERRORS[error]) from err
        name = label or action.replace("_", " ")
        raise HomeAssistantError(f"TalkToTesla could not {name}") from err
    return payload


def raise_for_closure_result(payload: dict[str, Any], *, label: str, verb: str) -> None:
    """Treat a guarded boot or frunk response as success only when result is sent."""
    result = payload.get("result")
    if result == "sent":
        return
    if isinstance(result, str) and result in _CLOSURE_MESSAGES:
        raise HomeAssistantError(_CLOSURE_MESSAGES[result].format(label=label))
    raise HomeAssistantError(
        f"TalkToTesla did not confirm that the {label} {verb} command was sent"
    )
