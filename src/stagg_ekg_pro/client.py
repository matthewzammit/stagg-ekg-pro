"""The Kettle client: read status and settings, change settings, and heat with safety checks."""

from __future__ import annotations

import asyncio
import logging
import time
from collections.abc import AsyncIterator, Callable
from dataclasses import dataclass
from datetime import datetime

import aiohttp

from . import record
from .errors import (
    CommandUncertainError,
    KettleConnectionError,
    KettleError,
    LostContactError,
    SafetyError,
    SafetyStop,
    UnsupportedFirmwareError,
)
from .models import ClockMode, FirmwareInfo, Language, Settings, State, Status, Units
from .safety import (
    HeatWatchdog,
    WatchdogLimits,
    check_command,
    check_target,
    estimate_water_litres,
    preflight,
)
from .transport import DEFAULT_MIN_INTERVAL, DEFAULT_TIMEOUT, HttpTransport
from .water import WaterTracker

_LOGGER = logging.getLogger(__name__)

MIN_FIRMWARE = (1, 2, 26)
TESTED_FIRMWARE = frozenset({"1.2.28"})
VERIFY_TIMEOUT_S = 8.0
STATE_CHANGE_TIMEOUT_S = 6.0


@dataclass(frozen=True, slots=True)
class HeatResult:
    status: Status
    seconds: float
    peak_rate_c_per_s: float
    water_estimate_l: float | None
    reached: bool = True
    """False if the kettle was switched off (by its button, the app, or another program) before it
    reached the target."""
    boiled: bool = False
    """True if the water boiled before the sensor showed the target; `heat()` then switched it off."""


class Kettle:
    """A Fellow Stagg EKG Pro on the local network.

    Use it as an async context manager, or call `close()` when done. Pass an existing aiohttp session
    (for example Home Assistant's) to share connections; the client then leaves it open.
    """

    def __init__(
        self,
        host: str,
        *,
        session: aiohttp.ClientSession | None = None,
        min_interval: float = DEFAULT_MIN_INTERVAL,
        timeout: float = DEFAULT_TIMEOUT,
        port: int = 80,
    ) -> None:
        self.host = host
        self.transport = HttpTransport(
            host, session=session, min_interval=min_interval, timeout=timeout, port=port
        )
        self.water = WaterTracker()
        """Best guess at whether there is water, kept up to date by every status read and heat."""
        self._last_settings: Settings | None = None

    async def __aenter__(self) -> Kettle:
        return self

    async def __aexit__(self, *exc: object) -> None:
        await self.close()

    async def close(self) -> None:
        await self.transport.close()

    # ---- reading -------------------------------------------------------------------------------

    async def status(self) -> Status:
        status = Status.from_json(await self.transport.get_status_json())
        self.water.observe(status)
        return status

    async def settings(self) -> Settings:
        self._last_settings = record.decode(await self.transport.get_settings_record())
        return self._last_settings

    async def firmware(self) -> FirmwareInfo:
        return FirmwareInfo.from_html(await self.transport.get_root_page())

    async def check_firmware(self) -> FirmwareInfo:
        """Raise UnsupportedFirmwareError below 1.2.26; log a warning on versions nobody has tested."""
        info = await self.firmware()
        if info.version_tuple < MIN_FIRMWARE:
            raise UnsupportedFirmwareError(
                f"Firmware {info.version} is older than 1.2.26, which added the endpoints this library uses"
            )
        if info.version not in TESTED_FIRMWARE:
            _LOGGER.warning("Firmware %s has not been tested with this library", info.version)
        return info

    async def watch(self, interval: float = 5.0) -> AsyncIterator[Status]:
        """Yield a status every `interval` seconds (never faster than the transport's pacing)."""
        while True:
            yield await self.status()
            await asyncio.sleep(max(0.0, interval - self.transport.min_interval))

    # ---- settings ------------------------------------------------------------------------------

    async def _write(self, payload: bytes, applied: Callable[[Settings], bool], what: str) -> Settings:
        """Write once, then read back until `applied` holds. Never re-sends the write."""
        await self.transport.post_settings_record(payload)
        deadline = time.monotonic() + VERIFY_TIMEOUT_S
        while True:
            current = await self.settings()
            if applied(current):
                return current
            if time.monotonic() > deadline:
                raise CommandUncertainError(f"Kettle did not confirm {what} within {VERIFY_TIMEOUT_S:g} s")

    async def set_target(self, celsius: float) -> Settings:
        """Set the target temperature in half-degree steps, from 40 °C. Does not start heating.

        The most the kettle heats to depends on its altitude setting (`Settings.max_target_c`). A
        target above that, up to 100 °C, is lowered to it, so 100 always means "boil".
        """
        target = check_target(celsius)
        known = self._last_settings or await self.settings()
        target = min(target, known.max_target_c)
        return await self._write(
            record.write_target(target), lambda s: abs(s.target_c - target) <= 0.6, f"target {target} °C"
        )

    async def set_units(self, units: Units) -> Settings:
        return await self._write(record.write_units(units), lambda s: s.units is units, f"units {units}")

    async def set_pre_boil(self, on: bool) -> Settings:
        """Pre-boil: boil first, then cool to the target (for water that should be boiled once)."""
        return await self._write(record.write_pre_boil(on), lambda s: s.pre_boil is on, f"pre-boil {on}")

    async def set_altitude(self, metres: int) -> Settings:
        """Altitude lowers the boiling point the kettle aims for. Stored in 30 m steps, 0-3000 m."""
        if not 0 <= metres <= record.ALTITUDE_MAX_M:
            raise SafetyError(f"Altitude {metres} m is outside 0-{record.ALTITUDE_MAX_M} m")
        stepped = round(metres / record.ALTITUDE_STEP_M) * record.ALTITUDE_STEP_M
        return await self._write(
            record.write_altitude(stepped),
            lambda s: abs(s.altitude_m - stepped) < 30,
            f"altitude {stepped} m",
        )

    async def set_clock(self, hour: int, minute: int) -> Settings:
        if not (0 <= hour <= 23 and 0 <= minute <= 59):
            raise SafetyError(f"Invalid time {hour}:{minute}")
        accepted = {(hour, minute), ((hour + (minute + 1) // 60) % 24, (minute + 1) % 60)}
        return await self._write(
            record.write_clock(hour, minute),
            lambda s: (s.clock_hour, s.clock_minute) in accepted,
            f"clock {hour:02d}:{minute:02d}",
        )

    async def sync_clock(self, now: datetime | None = None) -> Settings:
        """Set the kettle clock to `now` (default: this computer's local time)."""
        now = now or datetime.now()
        return await self.set_clock(now.hour, now.minute)

    async def set_clock_mode(self, mode: ClockMode) -> Settings:
        return await self._write(
            record.write_clock_mode(mode), lambda s: s.clock_mode == mode, f"clock mode {mode.name}"
        )

    async def set_hold(self, minutes: int) -> Settings:
        """How long the kettle keeps water at temperature after reaching it: 0, 15, 30, 45 or 60."""
        if minutes not in record.HOLD_CHOICES:
            raise SafetyError(f"Hold must be one of {record.HOLD_CHOICES}, not {minutes}")
        return await self._write(
            record.write_hold(minutes), lambda s: s.hold_minutes == minutes, f"hold {minutes} min"
        )

    async def set_chime(self, volume: int) -> Settings:
        """Chime volume 0 (off) to 10."""
        if not 0 <= volume <= 10:
            raise SafetyError(f"Chime volume must be 0-10, not {volume}")
        return await self._write(
            record.write_chime(volume), lambda s: s.chime_volume == volume, f"chime {volume}"
        )

    async def set_language(self, language: Language | int) -> Settings:
        if not 0 <= int(language) <= 6:
            raise SafetyError(f"Language must be 0-6, not {language}")
        return await self._write(
            record.write_language(language), lambda s: int(s.language) == int(language), "language"
        )

    async def disable_schedule(self) -> Settings:
        """Turn off scheduled heating. (Enabling a schedule is deliberately not offered: see SAFETY.md.)"""
        await self.transport.send_cli(check_command("setsetting schedon 0"))
        deadline = time.monotonic() + VERIFY_TIMEOUT_S
        while True:
            current = await self.settings()
            if not current.schedule.enabled:
                return current
            if time.monotonic() > deadline:
                raise CommandUncertainError("Kettle did not confirm the schedule was disabled")

    # ---- heating -------------------------------------------------------------------------------

    async def _wait_for_state(self, done: Callable[[Status], bool], what: str) -> Status:
        deadline = time.monotonic() + STATE_CHANGE_TIMEOUT_S
        while True:
            current = await self.status()
            if done(current):
                return current
            if current.state is State.NO_WATER:
                raise SafetyStop("no_water", "The kettle reports no water", current)
            if time.monotonic() > deadline:
                raise CommandUncertainError(f"Kettle did not confirm {what}; it reports {current.raw_state}")

    async def start_heating(self, target_c: float | None = None) -> Status:
        """Start heating after the safety preflight. Returns once the kettle reports it is heating.

        Prefer `heat()`, which also watches the kettle until it reaches temperature.
        """
        preflight(await self.status())
        self.water.check_can_heat()
        if target_c is not None:
            await self.set_target(target_c)
            preflight(await self.status())
        await self.transport.send_cli(check_command("ss S_Heat"))
        return await self._wait_for_state(lambda s: s.active, "heating started")

    async def stop_heating(self) -> Status:
        """Switch the kettle off. Safe to call in any state."""
        await self.transport.send_cli(check_command("ss S_Off"))
        return await self._wait_for_state(lambda s: not s.active, "heating stopped")

    async def heat(
        self,
        target_c: float | None = None,
        *,
        limits: WatchdogLimits | None = None,
        on_update: Callable[[Status], None] | None = None,
    ) -> HeatResult:
        """Heat to the target and watch it the whole way, switching off if any safety check trips.

        Returns when the kettle reaches the target (it then holds or switches off by its own setting).
        If the water boils before the sensor shows the target, it is switched off and `boiled` is True.
        Raises SafetyError if heating may not start, or SafetyStop (after switching off) if it was stopped.
        If the kettle stops answering mid-heat it keeps retrying for `limits.lost_contact_after_s`, then
        raises LostContactError: the kettle may still be heating, under its own protections only.
        """
        limits = limits or WatchdogLimits()
        start = await self.status()
        preflight(start)
        self.water.check_can_heat()
        boiling_point = (await self.settings()).boiling_point_c
        await self.start_heating(target_c)
        started_at = time.monotonic()
        watchdog = HeatWatchdog(start=start, started_at=started_at, limits=limits)
        last = start
        boiled = False
        while True:
            current = await self._status_while_heating(last, limits.lost_contact_after_s)
            last = current
            if on_update:
                on_update(current)
            tripped = watchdog.check(current, time.monotonic())
            if tripped:
                reason, message = tripped
                self.water.stopped(reason)
                await self._switch_off_after_trip()
                raise SafetyStop(reason, message, current)
            elapsed = time.monotonic() - started_at
            assert current.temperature_c is not None
            reached = current.holding or current.temperature_c >= current.target_c - 0.5
            switched_off = current.state is State.OFF and elapsed > STATE_CHANGE_TIMEOUT_S
            if not reached and not boiled:
                boiled = watchdog.boiling(current, time.monotonic(), boiling_point)
            if boiled and current.active:
                try:
                    current = await self.stop_heating()
                except (KettleConnectionError, CommandUncertainError) as err:
                    _LOGGER.warning("The water boils but switching off wasn't confirmed, retrying: %s", err)
                    continue
            if reached or switched_off or boiled:
                result = HeatResult(
                    status=current,
                    seconds=elapsed,
                    peak_rate_c_per_s=watchdog.peak_rate_c_per_s,
                    water_estimate_l=estimate_water_litres(watchdog.peak_rate_c_per_s),
                    reached=reached or boiled,
                    boiled=boiled,
                )
                self.water.heated(result.water_estimate_l)
                return result

    async def _status_while_heating(self, last: Status, give_up_after_s: float) -> Status:
        """Read the status, riding out short outages such as the kettle rejoining Wi-Fi."""
        lost_since: float | None = None
        while True:
            try:
                current = await self.status()
            except KettleConnectionError as err:
                now = time.monotonic()
                if lost_since is None:
                    lost_since = now
                    _LOGGER.warning("Lost contact with the kettle while heating, retrying: %s", err)
                if now - lost_since >= give_up_after_s:
                    raise LostContactError(
                        f"Lost contact with the kettle while it was heating ({err}). It may still be "
                        "heating under its own protections; check it.",
                        last,
                    ) from err
                await asyncio.sleep(1.0)
                continue
            if lost_since is not None:
                _LOGGER.warning("Contact restored after %.0f s", time.monotonic() - lost_since)
            return current

    async def _switch_off_after_trip(self) -> None:
        try:
            await self.stop_heating()
        except KettleError as err:  # report the trip, not the follow-up failure
            _LOGGER.error("Could not confirm the kettle switched off after a safety stop: %s", err)
