"""A simulated kettle that speaks the same HTTP protocol, for tests and for developing integrations.

It models water volume, heating, hold, lifting the kettle and running dry, and it reboots (like the
real one can) if it receives more than `burst_limit` requests within one second.

    python -m stagg_ekg_pro.fake --port 8080       # then: stagg-ekg --host 127.0.0.1:8080 status
"""

from __future__ import annotations

import argparse
import math
import struct
import time
from collections import deque
from dataclasses import dataclass, field

from aiohttp import web

from . import record
from .models import boiling_point_c, c_to_f

HOLD_TEMP_TOLERANCE = 0.5


@dataclass
class FakeKettle:
    water_litres: float = 0.6
    temperature_c: float = 22.0
    room_c: float = 22.0
    on_base: bool = True
    element_watts: float = 1200.0
    state: str = "S_Off"
    target_f: int = 185  # the kettle stores targets set from the dial or console in °F
    units_celsius: bool = True
    pre_boil: bool = False
    altitude_m: int = 0
    boil_reading_c: float | None = None
    """What the sensor shows when the water boils, if that is below the target (it can read low)."""
    schedule_enabled: bool = False
    schedule_temp_raw: int = 0x80C0
    schedule_hour: int = 0
    schedule_minute: int = 0
    clock_offset_min: int = 0
    clock_mode: int = 0
    hold_minutes: int = 15
    chime: int = 5
    language: int = 0
    revision: int = 0
    firmware: str = "1.2.28"
    burst_limit: int = 15
    time_scale: float = 1.0
    """Speed up simulated physics (heating, hold timer) for fast tests."""
    boot_time: float = field(default_factory=time.monotonic)
    _last_tick: float = field(default_factory=time.monotonic)
    _hold_started: float | None = None
    _requests: deque[float] = field(default_factory=deque)
    requests_served: int = 0
    reboots: int = 0
    offline: bool = False
    """While True, every request has its connection dropped, as when the kettle leaves Wi-Fi."""

    # ---- physics -------------------------------------------------------------------------------

    @property
    def target_c(self) -> float:
        """What `/temp` reports: like the real kettle, never above boiling at the altitude setting."""
        return round(min((self.target_f - 32) / 1.8, boiling_point_c(self.altitude_m)), 2)

    def tick(self) -> None:
        now = time.monotonic()
        dt = (now - self._last_tick) * self.time_scale
        self._last_tick = now
        heating = self.state in ("S_Heat", "S_StartupToTempr", "S_PreBoil")
        if heating and self.on_base:
            mass = max(self.water_litres, 0.02)  # an empty kettle heats its own metal very fast
            self.temperature_c += self.element_watts * dt / (4186 * mass)
            if self.boil_reading_c is not None and self.water_litres >= 0.05:
                self.temperature_c = min(self.temperature_c, self.boil_reading_c)
            if self.water_litres < 0.05 and self.temperature_c > 60:
                self.state = "S_NoWater"
            elif self.temperature_c >= self.target_c:
                self.temperature_c = self.target_c
                self.state = "S_Hold" if self.hold_minutes else "S_Off"
                self._hold_started = now
        elif self.state == "S_Hold":
            self.temperature_c = self.target_c
            if self._hold_started and (now - self._hold_started) * self.time_scale > self.hold_minutes * 60:
                self.state = "S_Off"
        else:
            self.temperature_c += (self.room_c - self.temperature_c) * (1 - math.exp(-dt / 1800))
        if not self.on_base and self.state != "S_Off":
            self.state = "S_Off"

    def reboot(self) -> None:
        self.reboots += 1
        self.boot_time = time.monotonic()
        self.state = "S_Off"
        self._requests.clear()

    # ---- protocol ------------------------------------------------------------------------------

    def status_json(self) -> str:
        temp = f"{self.temperature_c:.2f}" if self.on_base else "nan"
        pwm = {"S_Off": -10, "S_Hold": 20}.get(self.state, 100)
        uptime = int((time.monotonic() - self.boot_time) * 1000)
        return (
            f'{{"temp":{temp},"temp_set":{self.target_c:.2f},"state":"{self.state}",'
            f'"pwm":{pwm},"timestamp":{uptime}}}'
        )

    def settings_record(self) -> bytes:
        mask = 0x17F7 & ~0x0208 & ~0x0800
        mask |= 0x0200 if self.units_celsius else 0
        mask |= 0x0008 if self.schedule_enabled else 0
        mask |= 0x0800 if self.pre_boil else 0
        clock = time.localtime(time.time() + self.clock_offset_min * 60)
        rec = bytearray(17)
        struct.pack_into(
            "<HHHH", rec, 0, mask, 0x8000 | self.altitude_m, self.target_f, self.schedule_temp_raw
        )
        rec[8:17] = bytes(
            [
                self.schedule_minute,
                self.schedule_hour,
                clock.tm_min,
                clock.tm_hour,
                self.clock_mode,
                self.hold_minutes,
                self.chime,
                self.language,
                self.revision,
            ]
        )
        return bytes(rec)

    def apply_settings(self, data: bytes) -> None:
        if len(data) != 17:
            raise ValueError("record must be 17 bytes")
        mask, alt, target, sched = struct.unpack_from("<HHHH", data, 0)
        if mask & record.Field.ALTITUDE:
            self.altitude_m = alt & 0x7FFF
        if mask & record.Field.TARGET:
            self.target_f = round(c_to_f(record.decode_temperature(target)))
        if mask & record.Field.SCHEDULE:
            self.schedule_temp_raw, self.schedule_minute, self.schedule_hour = sched, data[8], data[9]
        if mask & record.Field.CLOCK:
            now = time.localtime()
            self.clock_offset_min = (data[11] * 60 + data[10]) - (now.tm_hour * 60 + now.tm_min)
        if mask & record.Field.CLOCK_MODE:
            self.clock_mode = data[12]
        if mask & record.Field.HOLD:
            self.hold_minutes = data[13]
        if mask & record.Field.CHIME:
            self.chime = data[14]
        if mask & record.Field.UNITS:
            self.units_celsius = bool(mask & record.Field.UNITS_CELSIUS)
        if mask & record.Field.PRE_BOIL:
            self.pre_boil = bool(mask & record.Field.PRE_BOIL_ON)
        if mask & record.Field.LANGUAGE:
            self.language = data[15]
        self.revision = (self.revision + 1) & 0xFF

    def run_command(self, cmd: str) -> None:
        words = cmd.split()
        if words in (["ss", "S_Heat"], ["setstate", "S_Heat"]) and self.on_base and self.state != "S_NoWater":
            self.state = "S_Heat"
        elif words in (["ss", "S_Off"], ["setstate", "S_Off"]):
            self.state = "S_Off"
        elif words[:2] == ["setsetting", "schedon"] and len(words) == 3:
            self.schedule_enabled = words[2] != "0"
        elif words[:2] == ["setsettingd", "settempr"] and len(words) == 3:
            self.target_f = round(float(words[2]))

    def root_page(self) -> str:
        return (
            f"<h1>EKG</h1>Current version: {self.firmware} CLI<br>Build time: 21:40:30<br>"
            f"Build date: Nov 12 2026<br>Boot partition: ota_0<br>Running partition: ota_0<br>"
        )

    # ---- web app -------------------------------------------------------------------------------

    def app(self) -> web.Application:
        @web.middleware
        async def pacing_guard(request: web.Request, handler):
            if self.offline:
                if request.transport is not None:
                    request.transport.abort()
                raise web.HTTPServiceUnavailable(text="offline")
            now = time.monotonic()
            self._requests.append(now)
            while self._requests and now - self._requests[0] > 1.0:
                self._requests.popleft()
            if len(self._requests) > self.burst_limit:
                self.reboot()
                raise web.HTTPServiceUnavailable(text="rebooting")
            self.requests_served += 1
            self.tick()
            return await handler(request)

        async def temp(_: web.Request) -> web.Response:
            return web.Response(text=self.status_json())

        async def api(request: web.Request) -> web.Response:
            if request.query_string != "i=0,p=0,d=0,t=3,s=1":
                return web.Response(status=400, text="cannot parse")
            if request.method == "POST":
                self.apply_settings(await request.read())
                return web.Response(text="OK")
            return web.Response(body=self.settings_record())

        async def cli(request: web.Request) -> web.Response:
            cmd = request.query.get("cmd")
            if cmd:
                self.run_command(cmd)
            return web.Response(text='<form action="cli" method="GET"><label>CLI Command:</label></form>')

        async def root(_: web.Request) -> web.Response:
            return web.Response(text=self.root_page(), content_type="text/html")

        app = web.Application(middlewares=[pacing_guard])
        app.router.add_get("/temp", temp)
        app.router.add_route("*", "/api", api)
        app.router.add_get("/cli", cli)
        app.router.add_get("/", root)
        return app


def main() -> None:
    parser = argparse.ArgumentParser(description="Run a simulated Stagg EKG Pro")
    parser.add_argument("--port", type=int, default=8080)
    parser.add_argument("--water", type=float, default=0.6, help="litres in the kettle (0 = empty)")
    parser.add_argument("--speed", type=float, default=1.0, help="physics speed-up factor")
    args = parser.parse_args()
    kettle = FakeKettle(water_litres=args.water, time_scale=args.speed)
    web.run_app(kettle.app(), host="127.0.0.1", port=args.port)


if __name__ == "__main__":
    main()
