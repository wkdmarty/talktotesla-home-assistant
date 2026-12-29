#!/usr/bin/env python3
"""Local TalkToTesla OAuth and fleet mock for Home Assistant runtime checks."""

from __future__ import annotations

from aiohttp import web

VIN = "5YJ3E7EAXPF000001"
PIN = "1234"
VEHICLES = [{"vin": VIN, "display_name": "Mock Model 3", "state": "online"}]
SUMMARY = {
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
    "vehicle_state": {"locked": True, "rt": 0, "ft": 0},
}
COMMANDS: list[str] = []
PIN_COMMANDS = {
    "lock": False,
    "unlock": True,
    "climate_start": False,
    "climate_stop": False,
    "charge_start": False,
    "charge_stop": False,
    "trunk": True,
    "frunk": True,
    "fart": False,
}
ACTION_SERVICE = {
    "trunk": "trunk",
    "trunk/open": "trunk",
    "trunk/close": "trunk",
    "frunk": "frunk",
    "frunk/open": "frunk",
    "frunk/close": "frunk",
    "climate/start": "climate_start",
    "climate/stop": "climate_stop",
    "charge/start": "charge_start",
    "charge/stop": "charge_stop",
}


async def authorize(request: web.Request) -> web.StreamResponse:
    redirect_uri = request.query.get("redirect_uri", "")
    state = request.query.get("state", "")
    location = f"{redirect_uri}?code=mock-code&state={state}"
    raise web.HTTPFound(location)


async def token(request: web.Request) -> web.Response:
    _ = await request.post()
    return web.json_response(
        {
            "access_token": "ttt_mock_access",
            "refresh_token": "ha_rt_mock_refresh",
            "token_type": "Bearer",
            "expires_in": 3600,
        }
    )


async def vehicles(request: web.Request) -> web.Response:
    _ = request
    return web.json_response({"vehicles": VEHICLES, "mock": True})


async def vehicle(request: web.Request) -> web.Response:
    _ = request
    return web.json_response({"vehicle": SUMMARY, "mock": True})


async def pin_settings(request: web.Request) -> web.Response:
    _ = request
    commands = dict(PIN_COMMANDS)
    commands.update(
        {
            "trunk_open": PIN_COMMANDS["trunk"],
            "trunk_close": PIN_COMMANDS["trunk"],
            "frunk_open": PIN_COMMANDS["frunk"],
            "frunk_close": PIN_COMMANDS["frunk"],
            "wake": False,
            "climate_temp": False,
        }
    )
    return web.json_response(
        {
            "pin_set": True,
            "pin_locked": False,
            "services": dict(PIN_COMMANDS),
            "commands": commands,
            "mock": True,
        }
    )


def _closure_result(action: str) -> dict:
    """Apply the guarded boot/frunk contract from TalkToTesla PR 71."""
    vehicle_state = SUMMARY["vehicle_state"]
    if action in {"trunk", "trunk/open", "trunk/close", "frunk", "frunk/open", "frunk/close"}:
        if action == "frunk/close":
            return {
                "result": "unsupported",
                "ok": False,
                "sent": False,
            }
        key = "rt" if action.startswith("trunk") else "ft"
        want_open = not action.endswith("/close")
        position = vehicle_state.get(key)
        if position is None:
            return {"result": "state_unknown", "ok": False, "sent": False}
        is_open = int(position) != 0
        if want_open and is_open:
            return {"result": "already_open", "ok": True, "sent": False}
        if not want_open and not is_open:
            return {"result": "already_closed", "ok": True, "sent": False}
        vehicle_state[key] = 1 if want_open else 0
        return {"result": "sent", "ok": True, "sent": True}
    return {"result": "sent", "ok": True, "sent": True}


def _submitted_pin(request: web.Request, body: dict) -> str:
    header = request.headers.get("X-TalkToTesla-Pin") or ""
    if header:
        return header
    return str(body.get("pin") or "")


async def command(request: web.Request) -> web.Response:
    action = request.match_info["action"]
    try:
        body = await request.json()
    except Exception:  # noqa: BLE001
        body = {}
    if not isinstance(body, dict):
        body = {}
    service = ACTION_SERVICE.get(action, action.replace("/", "_"))
    if PIN_COMMANDS.get(service):
        pin = _submitted_pin(request, body)
        if not pin:
            return web.json_response(
                {"error": "pin_required", "detail": "Enter your four-digit PIN."},
                status=403,
            )
        if pin != PIN:
            return web.json_response(
                {"error": "pin_incorrect", "detail": "That PIN is incorrect."},
                status=403,
            )
    COMMANDS.append(action)
    payload = {
        "vin": request.match_info["vin"],
        "action": action.replace("/", "_"),
        "mock": True,
    }
    if action in {"trunk", "trunk/open", "trunk/close", "frunk", "frunk/open", "frunk/close"}:
        payload.update(_closure_result(action))
    else:
        payload["ok"] = True
        if action == "unlock":
            SUMMARY["vehicle_state"]["locked"] = False
        elif action == "lock":
            SUMMARY["vehicle_state"]["locked"] = True
    return web.json_response(payload)


async def commands(request: web.Request) -> web.Response:
    _ = request
    return web.json_response(
        {
            "commands": COMMANDS,
            "rt": SUMMARY["vehicle_state"]["rt"],
            "ft": SUMMARY["vehicle_state"]["ft"],
            "locked": SUMMARY["vehicle_state"]["locked"],
            "pin_commands": PIN_COMMANDS,
        }
    )


async def set_pin_settings(request: web.Request) -> web.Response:
    """Change which mock commands require a PIN. The PIN itself is not logged."""
    body = await request.json()
    commands_map = body.get("commands") if isinstance(body, dict) else None
    if isinstance(commands_map, dict):
        for key, value in commands_map.items():
            if key in PIN_COMMANDS:
                PIN_COMMANDS[key] = bool(value)
    return web.json_response({"commands": PIN_COMMANDS})


def main() -> None:
    app = web.Application()
    app.router.add_get("/ha/oauth/authorize", authorize)
    app.router.add_post("/ha/oauth/token", token)
    app.router.add_get("/fleet/pin", pin_settings)
    app.router.add_get("/fleet/vehicles", vehicles)
    app.router.add_get("/fleet/vehicles/{vin}", vehicle)
    app.router.add_post("/fleet/vehicles/{vin}/{action:.*}", command)
    app.router.add_get("/mock/commands", commands)
    app.router.add_post("/mock/pin-settings", set_pin_settings)
    web.run_app(app, host="127.0.0.1", port=8765)


if __name__ == "__main__":
    main()
