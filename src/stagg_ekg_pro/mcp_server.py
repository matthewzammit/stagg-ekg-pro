"""MCP server: gives Claude Desktop, or any other MCP client, the kettle's controls as tools.

It runs on your own computer; the client starts it and talks to it over stdio. Nothing is hosted
and nothing is exposed to the internet. Every tool goes through this library, so all of its safety
checks apply.

    pip install "stagg-ekg-pro[mcp]"
    STAGG_EKG_HOST=192.168.1.50 stagg-ekg-mcp

Heating takes a few minutes, longer than a tool call should block, so `heat_kettle` starts a
watched heat in the background and returns once it is under way. The watchdog keeps running for as
long as the server does; `kettle_status` reports progress and how the heat ended.
"""

from __future__ import annotations

import argparse
import asyncio
import contextlib
import dataclasses
import enum
import os
from collections.abc import AsyncIterator, Callable
from typing import Any, Literal

from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from mcp.types import ToolAnnotations

from . import __version__
from .client import HeatResult, Kettle
from .errors import KettleError, LostContactError, SafetyError, SafetyStop
from .models import Settings, Status, Units
from .safety import WatchdogLimits

INSTRUCTIONS = """\
Controls a Fellow Stagg EKG Pro kettle on the user's home network.

Before heat_kettle, ask the user to confirm that the kettle has water in it and is on its base, and
pass water_confirmed=true only if they said so in this conversation. Heating takes a few minutes:
check progress with kettle_status. If heating is refused or stopped for safety, tell the user the
reason and don't retry unless they ask. Temperatures are in °C.
"""

HEAT_START_TIMEOUT_S = 45.0
"""How long heat_kettle waits for heating to be confirmed before returning anyway."""

Setting = Literal["target_c", "hold_minutes", "units", "chime_volume", "pre_boil", "altitude_m"]


def _plain(value: Any) -> Any:
    """Dataclasses and enums to JSON-friendly values."""
    if isinstance(value, enum.Enum):
        return value.value
    if dataclasses.is_dataclass(value) and not isinstance(value, type):
        return {f.name: _plain(getattr(value, f.name)) for f in dataclasses.fields(value) if f.name != "raw"}
    if isinstance(value, list | tuple):
        return [_plain(v) for v in value]
    return value


def _status(status: Status) -> dict[str, Any]:
    return {
        "temperature_c": status.temperature_c,
        "target_c": status.target_c,
        "state": status.state.value,
        "on_base": status.on_base,
        "heating": status.heating,
        "holding": status.holding,
    }


def _parse_bool(value: str) -> bool:
    text = value.strip().lower()
    if text in {"on", "true", "yes", "1"}:
        return True
    if text in {"off", "false", "no", "0"}:
        return False
    raise ToolError(f"Expected on or off, got {value!r}")


def build_server(kettle_factory: Callable[[], Kettle], limits: WatchdogLimits | None = None) -> MCPServer:
    """Build the server. `kettle_factory` makes the one Kettle that every tool shares; `limits` tunes
    the heat watchdog (see docs/SAFETY.md) and is best left at its defaults."""
    kettle: Kettle | None = None
    heat_task: asyncio.Task[HeatResult] | None = None
    last_heat: dict[str, Any] = {"state": "none"}

    def get_kettle() -> Kettle:
        nonlocal kettle
        if kettle is None:
            kettle = kettle_factory()
        return kettle

    @contextlib.asynccontextmanager
    async def lifespan(_server: MCPServer) -> AsyncIterator[None]:
        try:
            yield
        finally:
            if heat_task and not heat_task.done():
                heat_task.cancel()  # the kettle carries on as if its button had been pressed
            if kettle is not None:
                await kettle.close()

    server = MCPServer(
        name="stagg-ekg-pro",
        title="Fellow Stagg EKG Pro kettle",
        version=__version__,
        instructions=INSTRUCTIONS,
        lifespan=lifespan,
    )

    def record_outcome(task: asyncio.Task[HeatResult]) -> None:
        if task.cancelled():
            last_heat.update(
                state="not_watched", message="Stopped watching; the kettle may still be heating."
            )
            return
        err = task.exception()
        if err is None:
            result = task.result()
            temp = result.status.temperature_c
            if result.boiled:
                message = f"Boiled at {temp:.1f} °C after {result.seconds:.0f} s and switched off."
            elif result.reached:
                message = f"Reached {temp:.1f} °C in {result.seconds:.0f} s."
            else:
                message = f"Switched off at {temp:.1f} °C, before reaching the target."
            last_heat.update(
                state="reached" if result.reached else "switched_off",
                message=message,
                water_estimate_l=result.water_estimate_l,
            )
        elif isinstance(err, SafetyStop):
            last_heat.update(
                state="safety_stop", reason=err.reason, message=f"{err} The kettle was switched off."
            )
        elif isinstance(err, SafetyError):
            last_heat.update(state="refused", message=str(err))
        elif isinstance(err, LostContactError):
            last_heat.update(state="lost_contact", message=str(err))
        else:
            last_heat.update(state="error", message=str(err))

    @server.tool(
        annotations=ToolAnnotations(title="Kettle status", read_only_hint=True, open_world_hint=False)
    )
    async def kettle_status() -> dict[str, Any]:
        """Water temperature, target, state, whether it's on its base, the water guess, and the last heat."""
        k = get_kettle()
        try:
            status = await k.status()
        except KettleError as err:
            raise ToolError(str(err)) from err
        heat = dict(last_heat)
        heat["watching"] = heat_task is not None and not heat_task.done()
        return {
            **_status(status),
            "water": k.water.state.value,
            "water_estimate_l": k.water.estimate_l,
            "last_heat": heat,
        }

    @server.tool(
        annotations=ToolAnnotations(title="Kettle settings", read_only_hint=True, open_world_hint=False)
    )
    async def kettle_settings() -> dict[str, Any]:
        """Every setting: units, target, hold time, pre-boil, chime, altitude, clock, language, schedule."""
        try:
            return _plain(await get_kettle().settings())
        except KettleError as err:
            raise ToolError(str(err)) from err

    @server.tool(
        annotations=ToolAnnotations(title="Heat the kettle", destructive_hint=False, open_world_hint=False)
    )
    async def heat_kettle(target_c: float, water_confirmed: bool) -> dict[str, Any]:
        """Heat to target_c (40-100 °C) with the safety watchdog running.

        100 means boil: the target is lowered to the boiling point for the kettle's altitude setting.

        Only call this after the user has confirmed, in this conversation, that the kettle has water
        and is on its base; pass water_confirmed=true to say so. Returns once heating has started;
        use kettle_status to follow it.
        """
        nonlocal heat_task
        if not water_confirmed:
            raise ToolError("Ask the user to confirm the kettle has water and is on its base first.")
        if heat_task is not None and not heat_task.done():
            raise ToolError("Already heating. Use kettle_status to follow it, or stop_kettle to stop.")
        k = get_kettle()
        started = asyncio.Event()
        heat_task = asyncio.create_task(k.heat(target_c, limits=limits, on_update=lambda _s: started.set()))
        heat_task.add_done_callback(record_outcome)
        last_heat.clear()
        last_heat.update(state="heating", target_c=target_c)
        waiter = asyncio.create_task(started.wait())
        await asyncio.wait(
            {heat_task, waiter}, timeout=HEAT_START_TIMEOUT_S, return_when=asyncio.FIRST_COMPLETED
        )
        waiter.cancel()
        if heat_task.done():
            record_outcome(heat_task)
            raise ToolError(last_heat.get("message", "Heating didn't start."))
        if not started.is_set():
            return {
                "heating": "unconfirmed",
                "message": "Heating hasn't been confirmed yet; check kettle_status.",
            }
        return {
            "heating": True,
            "target_c": target_c,
            "message": "Heating. The library is watching it and will switch it off if anything looks wrong.",
        }

    @server.tool(
        annotations=ToolAnnotations(
            title="Switch the kettle off", idempotent_hint=True, open_world_hint=False
        )
    )
    async def stop_kettle() -> dict[str, Any]:
        """Switch the kettle off (stops heating or holding). Safe to call at any time."""
        if heat_task is not None and not heat_task.done():
            heat_task.cancel()
        try:
            status = await get_kettle().stop_heating()
        except KettleError as err:
            raise ToolError(str(err)) from err
        last_heat.update(state="stopped", message="Switched off on request.")
        return _status(status)

    @server.tool(annotations=ToolAnnotations(title="Change a kettle setting", open_world_hint=False))
    async def change_setting(setting: Setting, value: str) -> dict[str, Any]:
        """Change one setting; the kettle is read back to confirm it took.

        target_c: 40-100, lowered to boiling at the altitude setting. hold_minutes: 0, 15, 30, 45
        or 60. units: C or F. chime_volume: 0-10.
        pre_boil: on or off. altitude_m: 0-3000, in 30 m steps.
        """
        k = get_kettle()
        try:
            if setting == "target_c":
                settings: Settings = await k.set_target(float(value))
            elif setting == "hold_minutes":
                settings = await k.set_hold(int(value))
            elif setting == "units":
                settings = await k.set_units(Units(value.strip().upper()[:1]))
            elif setting == "chime_volume":
                settings = await k.set_chime(int(value))
            elif setting == "pre_boil":
                settings = await k.set_pre_boil(_parse_bool(value))
            else:
                settings = await k.set_altitude(int(value))
        except ValueError as err:
            raise ToolError(f"Invalid value for {setting}: {value!r}") from err
        except KettleError as err:
            raise ToolError(str(err)) from err
        return _plain(settings)

    @server.tool(
        annotations=ToolAnnotations(
            title="Sync the kettle clock", idempotent_hint=True, open_world_hint=False
        )
    )
    async def sync_kettle_clock() -> dict[str, Any]:
        """Set the kettle's clock to this computer's local time."""
        try:
            settings = await get_kettle().sync_clock()
        except KettleError as err:
            raise ToolError(str(err)) from err
        return {"clock_hour": settings.clock_hour, "clock_minute": settings.clock_minute}

    return server


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(
        prog="stagg-ekg-mcp", description="MCP server for a Stagg EKG Pro kettle"
    )
    parser.add_argument(
        "--host", default=os.environ.get("STAGG_EKG_HOST"), help="kettle IP (or STAGG_EKG_HOST)"
    )
    args = parser.parse_args(argv)
    if not args.host:
        parser.error("give --host or set STAGG_EKG_HOST")
    build_server(lambda: Kettle(args.host)).run("stdio")


if __name__ == "__main__":
    main()
