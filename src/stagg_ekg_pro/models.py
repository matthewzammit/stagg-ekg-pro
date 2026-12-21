"""Data the kettle reports: live status, settings and firmware details."""

from __future__ import annotations

import json
import math
import re
from dataclasses import dataclass
from enum import IntEnum, StrEnum

from .errors import InvalidResponseError


class State(StrEnum):
    """Operating state, from the `state` field of `GET /temp`.

    The kettle reports these with mixed case (`S_Off`, `S_Hold`); parsing ignores case.
    """

    OFF = "S_Off"
    STANDBY = "S_Standby"
    HEAT = "S_Heat"
    STARTUP_TO_TEMP = "S_StartupToTempr"
    PRE_BOIL = "S_PreBoil"
    HOLD = "S_Hold"
    NO_WATER = "S_NoWater"
    FAIL = "S_FAIL"
    OTA = "S_OTA"
    UNKNOWN = "unknown"

    @classmethod
    def parse(cls, raw: str) -> State:
        for member in cls:
            if member.value.lower() == raw.strip().lower():
                return member
        return cls.UNKNOWN


HEATING_STATES = frozenset({State.HEAT, State.STARTUP_TO_TEMP, State.PRE_BOIL})
ACTIVE_STATES = HEATING_STATES | {State.HOLD}
FAULT_STATES = frozenset({State.NO_WATER, State.FAIL, State.OTA})


class Units(StrEnum):
    CELSIUS = "C"
    FAHRENHEIT = "F"


class ClockMode(IntEnum):
    OFF = 0
    DIGITAL = 1
    ANALOG = 2


class Language(IntEnum):
    """Display language. Values 5 and 6 exist but their languages are unconfirmed."""

    ENGLISH = 0
    FRENCH = 1
    SPANISH = 2
    CHINESE_SIMPLIFIED = 3
    CHINESE_TRADITIONAL = 4


BOILING_DROP_C_PER_M = 0.0036


def boiling_point_c(altitude_m: float) -> float:
    """The highest target the kettle heats to at its altitude setting: 100 °C minus 0.36 °C per 100 m.

    This is the kettle's own rule, measured on firmware 1.2.28 at 0, 120, 420, 1500 and 3000 m.
    """
    return 100.0 - BOILING_DROP_C_PER_M * altitude_m


def f_to_c(f: float) -> float:
    return (f - 32) / 1.8


def c_to_f(c: float) -> float:
    return c * 1.8 + 32


@dataclass(frozen=True, slots=True)
class Status:
    """A live reading from `GET /temp`."""

    temperature_c: float | None
    """Water temperature. None when the kettle is off its base (the firmware reports `nan`)."""
    target_c: float
    state: State
    raw_state: str
    heater_pwm: int | None
    """Heater controller output (`pwm`): -10 idle, up to about 110 at full power, about 20 holding."""
    uptime_ms: int | None
    """Milliseconds since the kettle booted (`timestamp`). A drop means it restarted."""

    @property
    def on_base(self) -> bool:
        return self.temperature_c is not None

    @property
    def heating(self) -> bool:
        return self.state in HEATING_STATES

    @property
    def holding(self) -> bool:
        return self.state is State.HOLD

    @property
    def active(self) -> bool:
        """Heating or holding: the element may be powered."""
        return self.state in ACTIVE_STATES

    @property
    def no_water(self) -> bool:
        return self.state is State.NO_WATER

    @classmethod
    def from_json(cls, text: str) -> Status:
        # A lifted kettle reports a bare `nan`, which is not valid JSON.
        cleaned = re.sub(r'("temp"\s*:\s*)[-+]?nan\b', r"\1null", text, flags=re.IGNORECASE)
        try:
            data = json.loads(cleaned)
            temp = data["temp"]
            target = float(data["temp_set"])
            raw_state = str(data["state"])
        except (ValueError, KeyError, TypeError) as err:
            raise InvalidResponseError(f"Unexpected /temp response: {text[:120]!r}") from err
        temperature = None if temp is None or math.isnan(float(temp)) else float(temp)
        if temperature is not None and not -20 <= temperature <= 130:
            raise InvalidResponseError(f"Temperature out of range: {temperature}")
        pwm, uptime = data.get("pwm"), data.get("timestamp")
        return cls(
            temperature_c=temperature,
            target_c=target,
            state=State.parse(raw_state),
            raw_state=raw_state,
            heater_pwm=int(pwm) if isinstance(pwm, int | float) else None,
            uptime_ms=int(uptime) if isinstance(uptime, int | float) else None,
        )


@dataclass(frozen=True, slots=True)
class Schedule:
    enabled: bool
    hour: int
    minute: int
    target_c: float
    """Factory value is 0x80C0, which decodes to 96 °C."""


@dataclass(frozen=True, slots=True)
class Settings:
    """The 17-byte settings record from `GET /api?...t=3...` (see docs/PROTOCOL.md)."""

    units: Units
    target_c: float
    pre_boil: bool
    altitude_m: int
    schedule: Schedule
    clock_hour: int
    clock_minute: int
    clock_mode: ClockMode | int
    hold_minutes: int
    chime_volume: int
    language: Language | int
    revision: int
    """Byte 16: a counter the kettle bumps on every settings change."""
    raw: bytes

    @property
    def boiling_point_c(self) -> float:
        """The kettle's own maximum, from its altitude setting."""
        return boiling_point_c(self.altitude_m)

    @property
    def max_target_c(self) -> float:
        """The highest half-degree target at or below the kettle's maximum, such as 99.5 at 120 m."""
        return math.floor(self.boiling_point_c * 2) / 2


@dataclass(frozen=True, slots=True)
class FirmwareInfo:
    """Parsed from the kettle's root page (`GET /`)."""

    version: str
    build_date: str | None
    running_partition: str | None
    raw: str

    @property
    def version_tuple(self) -> tuple[int, ...]:
        return tuple(int(p) for p in re.findall(r"\d+", self.version)[:3])

    @classmethod
    def from_html(cls, html: str) -> FirmwareInfo:
        text = re.sub(r"<[^>]+>", "\n", html)
        version = re.search(r"Current version:\s*([0-9][0-9.]*)", text)
        if not version:
            raise InvalidResponseError("Root page has no firmware version")
        date = re.search(r"Build date:\s*([^\n]+)", text)
        running = re.search(r"Running partition:\s*([^\n]+)", text)
        return cls(
            version=version.group(1).rstrip("."),
            build_date=date.group(1).strip() if date else None,
            running_partition=running.group(1).strip() if running else None,
            raw=text,
        )
