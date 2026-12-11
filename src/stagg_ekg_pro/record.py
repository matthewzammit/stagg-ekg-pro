"""Encode and decode the kettle's 17-byte settings record.

The same record is served over Wi-Fi (`GET`/`POST /api?i=0,p=0,d=0,t=3,s=1`) and Bluetooth
(characteristic 2291c4b5). Bytes 0-1 are a little-endian mask. On a read it says which fields are
present; on a write it selects the fields to change, and the kettle keeps every other field.
Full byte table: docs/PROTOCOL.md.
"""

from __future__ import annotations

import struct
from enum import IntFlag

from .errors import InvalidResponseError
from .models import ClockMode, Language, Schedule, Settings, Units, f_to_c

RECORD_LENGTH = 17


class Field(IntFlag):
    ALTITUDE = 0x0001
    TARGET = 0x0002
    SCHEDULE = 0x0004
    SCHEDULE_ENABLED = 0x0008  # value bit, not a selector
    CLOCK = 0x0010
    CLOCK_MODE = 0x0020
    HOLD = 0x0040
    CHIME = 0x0080
    UNITS = 0x0100
    UNITS_CELSIUS = 0x0200  # value bit
    PRE_BOIL = 0x0400
    PRE_BOIL_ON = 0x0800  # value bit
    LANGUAGE = 0x1000


HOLD_CHOICES = (0, 15, 30, 45, 60)
ALTITUDE_STEP_M = 30
ALTITUDE_MAX_M = 3000


def decode_temperature(raw: int) -> float:
    """Bit 15 set: half-degrees Celsius. Clear: whole degrees Fahrenheit (the kettle uses both)."""
    if raw & 0x8000:
        return (raw & 0x7FFF) / 2
    return round(f_to_c(raw), 2)


def encode_temperature(celsius: float) -> int:
    return 0x8000 | round(celsius * 2)


def decode(data: bytes) -> Settings:
    if len(data) != RECORD_LENGTH:
        raise InvalidResponseError(f"Settings record is {len(data)} bytes, expected {RECORD_LENGTH}")
    mask, alt, target, sched_temp = struct.unpack_from("<HHHH", data, 0)
    if not mask & Field.UNITS or not mask & Field.TARGET:
        raise InvalidResponseError(f"Settings record mask {mask:#06x} lacks units or target")
    altitude = alt & 0x7FFF if alt & 0x8000 else round((alt & 0x7FFF) * 0.3048)
    clock_mode, language = data[12], data[15]
    return Settings(
        units=Units.CELSIUS if mask & Field.UNITS_CELSIUS else Units.FAHRENHEIT,
        target_c=decode_temperature(target),
        pre_boil=bool(mask & Field.PRE_BOIL_ON),
        altitude_m=altitude,
        schedule=Schedule(
            enabled=bool(mask & Field.SCHEDULE_ENABLED),
            hour=data[9],
            minute=data[8],
            target_c=decode_temperature(sched_temp),
        ),
        clock_hour=data[11],
        clock_minute=data[10],
        clock_mode=ClockMode(clock_mode) if clock_mode in ClockMode._value2member_map_ else clock_mode,
        hold_minutes=data[13],
        chime_volume=data[14],
        language=Language(language) if language in Language._value2member_map_ else language,
        revision=data[16],
        raw=bytes(data),
    )


def _record(mask: int) -> bytearray:
    rec = bytearray(RECORD_LENGTH)
    struct.pack_into("<H", rec, 0, mask)
    return rec


def write_target(celsius: float) -> bytes:
    rec = _record(Field.TARGET)
    struct.pack_into("<H", rec, 4, encode_temperature(celsius))
    return bytes(rec)


def write_units(units: Units) -> bytes:
    return bytes(_record(Field.UNITS | (Field.UNITS_CELSIUS if units is Units.CELSIUS else 0)))


def write_pre_boil(on: bool) -> bytes:
    return bytes(_record(Field.PRE_BOIL | (Field.PRE_BOIL_ON if on else 0)))


def write_altitude(metres: int) -> bytes:
    rec = _record(Field.ALTITUDE)
    struct.pack_into("<H", rec, 2, 0x8000 | metres)
    return bytes(rec)


def write_clock(hour: int, minute: int) -> bytes:
    rec = _record(Field.CLOCK)
    rec[10], rec[11] = minute, hour
    return bytes(rec)


def write_clock_mode(mode: ClockMode) -> bytes:
    rec = _record(Field.CLOCK_MODE)
    rec[12] = int(mode)
    return bytes(rec)


def write_hold(minutes: int) -> bytes:
    rec = _record(Field.HOLD)
    rec[13] = minutes
    return bytes(rec)


def write_chime(volume: int) -> bytes:
    rec = _record(Field.CHIME)
    rec[14] = volume
    return bytes(rec)


def write_language(language: Language | int) -> bytes:
    rec = _record(Field.LANGUAGE)
    rec[15] = int(language)
    return bytes(rec)


def write_schedule_time(hour: int, minute: int, celsius: float) -> bytes:
    """Schedule time and temperature. This never enables the schedule (the enable bit stays 0)."""
    rec = _record(Field.SCHEDULE)
    struct.pack_into("<H", rec, 6, encode_temperature(celsius))
    rec[8], rec[9] = minute, hour
    return bytes(rec)
