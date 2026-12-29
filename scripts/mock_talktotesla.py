#!/usr/bin/env python3
"""Local TalkToTesla OAuth and fleet mock for Home Assistant runtime checks."""

from __future__ import annotations

from aiohttp import web

VIN = "5YJ3E7EAXPF000001"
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


async def command(request: web.Request) -> web.Response:
    return web.json_response(
        {
            "vin": request.match_info["vin"],
            "action": request.match_info["action"],
            "ok": True,
            "mock": True,
        }
    )


def main() -> None:
    app = web.Application()
    app.router.add_get("/ha/oauth/authorize", authorize)
    app.router.add_post("/ha/oauth/token", token)
    app.router.add_get("/fleet/vehicles", vehicles)
    app.router.add_get("/fleet/vehicles/{vin}", vehicle)
    app.router.add_post("/fleet/vehicles/{vin}/{action:.*}", command)
    web.run_app(app, host="127.0.0.1", port=8765)


if __name__ == "__main__":
    main()
