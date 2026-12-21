"""Command-line tool: `stagg-ekg --host 192.168.1.50 status` (or set STAGG_EKG_HOST)."""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import sys
from dataclasses import asdict

from . import Kettle, KettleError, LostContactError, SafetyStop
from .models import ClockMode, Language, Settings, Status, Units

SETTERS = {
    "target": ("set_target", float, "°C, 40 up to boiling (100 or less, by altitude)"),
    "units": ("set_units", lambda v: Units(v.upper()), "C or F"),
    "hold": ("set_hold", int, "minutes: 0, 15, 30, 45, 60"),
    "chime": ("set_chime", int, "0-10"),
    "pre-boil": ("set_pre_boil", lambda v: v.lower() in ("1", "on", "true", "yes"), "on or off"),
    "altitude": ("set_altitude", int, "metres, 0-3000"),
    "clock-mode": ("set_clock_mode", lambda v: ClockMode[v.upper()], "off, digital or analog"),
    "language": (
        "set_language",
        lambda v: Language[v.upper()] if not v.isdigit() else int(v),
        "e.g. english",
    ),
}


def _fmt_status(s: Status) -> str:
    temp = f"{s.temperature_c:.1f} °C" if s.temperature_c is not None else "— (off base)"
    flags = [f for f, on in (("heating", s.heating), ("holding", s.holding), ("NO WATER", s.no_water)) if on]
    lines = [
        f"state    {s.raw_state}{'  (' + ', '.join(flags) + ')' if flags else ''}",
        f"water    {temp}",
        f"target   {s.target_c:.1f} °C",
        f"on base  {'yes' if s.on_base else 'no'}",
    ]
    if s.uptime_ms is not None:
        lines.append(f"uptime   {s.uptime_ms / 3_600_000:.1f} h")
    return "\n".join(lines)


def _fmt_settings(s: Settings) -> str:
    sched = s.schedule
    display = getattr(s.clock_mode, "name", s.clock_mode)
    sched_on = "on" if sched.enabled else "off"
    return "\n".join(
        [
            f"units       {s.units.value}",
            f"target      {s.target_c:.1f} °C",
            f"hold        {s.hold_minutes} min",
            f"pre-boil    {'on' if s.pre_boil else 'off'}",
            f"chime       {s.chime_volume}/10",
            f"altitude    {s.altitude_m} m",
            f"clock       {s.clock_hour:02d}:{s.clock_minute:02d} (display {display})",
            f"schedule    {sched_on}, {sched.hour:02d}:{sched.minute:02d} to {sched.target_c:.1f} °C",
            f"language    {getattr(s.language, 'name', s.language)}",
        ]
    )


def _jsonable(obj):
    data = asdict(obj)
    data.pop("raw", None)
    return json.dumps(data, default=str, indent=2)


async def _run(args: argparse.Namespace) -> int:
    async with Kettle(args.host) as kettle:
        if args.command == "status":
            s = await kettle.status()
            print(_jsonable(s) if args.json else _fmt_status(s))
        elif args.command == "settings":
            s = await kettle.settings()
            print(_jsonable(s) if args.json else _fmt_settings(s))
        elif args.command == "firmware":
            info = await kettle.check_firmware()
            print(f"firmware {info.version}, built {info.build_date}, running {info.running_partition}")
        elif args.command == "set":
            method, convert, _ = SETTERS[args.name]
            s = await getattr(kettle, method)(convert(args.value))
            print(_fmt_settings(s))
        elif args.command == "sync-clock":
            s = await kettle.sync_clock()
            print(f"clock set to {s.clock_hour:02d}:{s.clock_minute:02d}")
        elif args.command == "off":
            s = await kettle.stop_heating()
            print(f"off ({s.raw_state})")
        elif args.command == "heat":
            print("Heating. Ctrl+C stops watching but leaves the kettle heating normally.", flush=True)
            result = await kettle.heat(
                args.target,
                on_update=lambda s: print(f"  {s.temperature_c:5.1f} °C  {s.raw_state}", flush=True),
            )
            est = f", about {result.water_estimate_l:.1f} L of water" if result.water_estimate_l else ""
            temp, secs = result.status.temperature_c, result.seconds
            if result.boiled:
                print(f"Boiled at {temp:.1f} °C after {secs:.0f} s and switched off{est}")
            elif result.reached:
                print(f"Reached {temp:.1f} °C in {secs:.0f} s{est}")
            else:
                target = result.status.target_c
                print(f"Switched off at {temp:.1f} °C after {secs:.0f} s, before reaching {target:.0f} °C")
        elif args.command == "watch":
            async for s in kettle.watch(args.interval):
                temp = f"{s.temperature_c:5.1f} °C" if s.temperature_c is not None else "  off base"
                print(f"{temp}  target {s.target_c:.1f}  {s.raw_state}", flush=True)
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="stagg-ekg", description="Local control for the Fellow Stagg EKG Pro (unofficial)."
    )
    parser.add_argument("--host", default=os.environ.get("STAGG_EKG_HOST"), help="kettle IP or host[:port]")
    parser.add_argument("--json", action="store_true", help="machine-readable output")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("status", help="live temperature and state")
    sub.add_parser("settings", help="all settings")
    sub.add_parser("firmware", help="firmware version and support check")
    heat = sub.add_parser("heat", help="heat with safety checks, watching until it reaches temperature")
    heat.add_argument("target", type=float, nargs="?", help="°C; default keeps the current target")
    sub.add_parser("off", help="switch heating off")
    setp = sub.add_parser("set", help="change a setting")
    setp.add_argument("name", choices=sorted(SETTERS))
    setp.add_argument("value", help="; ".join(f"{k}: {v[2]}" for k, v in SETTERS.items()))
    sub.add_parser("sync-clock", help="set the kettle clock to this computer's time")
    watch = sub.add_parser("watch", help="print status repeatedly")
    watch.add_argument("--interval", type=float, default=5.0)
    args = parser.parse_args(argv)
    if not args.host:
        parser.error("give --host or set STAGG_EKG_HOST")
    try:
        return asyncio.run(_run(args))
    except SafetyStop as stop:
        print(f"SAFETY STOP ({stop.reason}): {stop} — the kettle was switched off", file=sys.stderr)
        return 2
    except LostContactError as err:
        print(f"LOST CONTACT: {err}", file=sys.stderr)
        return 3
    except KettleError as err:
        print(f"error: {err}", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        return 130


if __name__ == "__main__":
    sys.exit(main())
