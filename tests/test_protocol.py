"""Parsing and encoding, checked against bytes captured from real kettles."""

import pytest

from stagg_ekg_pro import record
from stagg_ekg_pro.errors import InvalidResponseError
from stagg_ekg_pro.models import ClockMode, FirmwareInfo, Language, State, Status, Units

# Captured from a Stagg EKG Pro on firmware 1.2.28 (this project's test kettle), 2026-12-11.
LIVE_1228 = bytes.fromhex("f717a481b900c08000003a05000f050000")
# From bramboe/stagg-ekg-plus-ha tests (firmware 1.2.26).
LIVE_1226 = bytes.fromhex("f71700006800c08000002515011e000006")
# Posted on the Home Assistant forum (BLE read, thread 653995).
FORUM_BLE = bytes.fromhex("f7170080c880c0800000060c001e01003b")


def test_decode_live_1228():
    s = record.decode(LIVE_1228)
    assert s.units is Units.CELSIUS
    assert s.target_c == pytest.approx(85.0, abs=0.01)  # stored as 185 °F
    assert s.altitude_m == 420
    assert (s.clock_hour, s.clock_minute) == (5, 58)
    assert s.clock_mode is ClockMode.OFF
    assert s.hold_minutes == 15
    assert s.chime_volume == 5
    assert s.language is Language.ENGLISH
    assert not s.pre_boil
    assert not s.schedule.enabled
    assert s.schedule.target_c == 96.0


def test_decode_1226_fahrenheit_target():
    s = record.decode(LIVE_1226)
    assert s.target_c == pytest.approx(40.0, abs=0.01)  # 104 °F
    assert (s.clock_hour, s.clock_minute, s.hold_minutes) == (21, 37, 30)
    assert s.clock_mode is ClockMode.DIGITAL


def test_decode_half_degree_celsius_target():
    s = record.decode(FORUM_BLE)
    assert s.target_c == 100.0
    assert s.altitude_m == 0
    assert (s.clock_hour, s.clock_minute) == (12, 6)
    assert s.revision == 0x3B


@pytest.mark.parametrize("bad", [b"", LIVE_1228[:16], LIVE_1228 + b"\0"])
def test_decode_rejects_wrong_length(bad):
    with pytest.raises(InvalidResponseError):
        record.decode(bad)


def test_decode_rejects_missing_target():
    data = bytearray(LIVE_1228)
    data[0] &= ~0x02
    with pytest.raises(InvalidResponseError):
        record.decode(bytes(data))


def test_write_payloads_select_only_their_field():
    assert record.write_chime(4) == bytes.fromhex("8000") + bytes(12) + b"\x04" + bytes(2)
    assert record.write_target(85).hex() == "0200" + "0000" + "aa80" + "00" * 11
    assert record.write_units(Units.CELSIUS)[:2] == bytes.fromhex("0003")
    assert record.write_units(Units.FAHRENHEIT)[:2] == bytes.fromhex("0001")
    assert record.write_pre_boil(True)[:2] == bytes.fromhex("000c")
    assert record.write_pre_boil(False)[:2] == bytes.fromhex("0004")
    assert record.write_altitude(420)[:4] == bytes.fromhex("0100a481")
    clock = record.write_clock(7, 59)
    assert clock[:2] == bytes.fromhex("1000") and (clock[11], clock[10]) == (7, 59)
    assert all(len(p) == 17 for p in (record.write_hold(30), record.write_language(1)))


def test_status_parses_live_json():
    s = Status.from_json('{"temp":85.17,"temp_set":85.00,"state":"S_Hold","pwm":20,"timestamp":168520263}')
    assert s.temperature_c == 85.17 and s.target_c == 85.0
    assert s.state is State.HOLD and s.holding and s.active and not s.heating
    assert s.heater_pwm == 20 and s.uptime_ms == 168520263


@pytest.mark.parametrize("nan", ["nan", "-nan", "NaN", "+nan"])
def test_status_lifted_kettle_reports_nan(nan):
    s = Status.from_json(f'{{"temp":{nan},"temp_set":85.00,"state":"S_Off","pwm":-10,"timestamp":1}}')
    assert s.temperature_c is None and not s.on_base


def test_status_unknown_state_is_kept():
    s = Status.from_json('{"temp":20,"temp_set":85,"state":"S_Mystery"}')
    assert s.state is State.UNKNOWN and s.raw_state == "S_Mystery"


@pytest.mark.parametrize("text", ["", "<html>", '{"temp":20}', '{"temp":500,"temp_set":85,"state":"S_Off"}'])
def test_status_rejects_bad_json(text):
    with pytest.raises(InvalidResponseError):
        Status.from_json(text)


def test_firmware_page():
    html = (
        "<h1>EKG</h1>Current version: 1.2.28 CLI<br>Build time: 21:40:30<br>"
        "Build date: Nov 12 2026<br>Boot partition: ota_0<br>Running partition: ota_0<br>"
    )
    info = FirmwareInfo.from_html(html)
    assert info.version == "1.2.28" and info.version_tuple == (1, 2, 28)
    assert info.build_date == "Nov 12 2026" and info.running_partition == "ota_0"
