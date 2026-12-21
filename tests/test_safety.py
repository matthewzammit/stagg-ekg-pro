import csv
from pathlib import Path

import pytest

from stagg_ekg_pro.errors import SafetyError
from stagg_ekg_pro.models import State, Status, boiling_point_c
from stagg_ekg_pro.safety import (
    DANGEROUS_COMMANDS,
    HeatWatchdog,
    check_command,
    check_target,
    estimate_water_litres,
    preflight,
)


def status(temp=25.0, state="S_Off", target=85.0, uptime=1000):
    return Status(temp, target, State.parse(state), state, -10, uptime)


@pytest.mark.parametrize("cmd", ["ss S_Heat", "ss S_Off", "setsetting schedon 0"])
def test_allowed_commands(cmd):
    assert check_command(cmd) == cmd


@pytest.mark.parametrize(
    "cmd",
    sorted(DANGEROUS_COMMANDS)
    + ["ss S_Heat extra", "ss S_Hold", "setsetting schedon 1", "help", "prtsettings", "", "ss  S_Heat"],
)
def test_everything_else_is_refused(cmd):
    with pytest.raises(SafetyError):
        check_command(cmd)


def test_target_limits():
    assert check_target(85.3) == 85.5
    for bad in (39.5, 100.5, -1, 212):
        with pytest.raises(SafetyError):
            check_target(bad)


@pytest.mark.parametrize(
    "s",
    [
        status(temp=None),
        status(state="S_NoWater"),
        status(state="S_FAIL"),
        status(state="S_OTA"),
        status(state="S_Weird"),
    ],
)
def test_preflight_refuses(s):
    with pytest.raises(SafetyError):
        preflight(s)


def test_preflight_allows_normal_states():
    for state in ("S_Off", "S_Hold", "S_Heat"):
        preflight(status(state=state))


def run(watchdog, readings):
    """Feed (seconds, status) pairs; return the first trip reason or None."""
    for t, s in readings:
        tripped = watchdog.check(s, t)
        if tripped:
            return tripped[0]
    return None


def test_normal_heating_passes():
    start = status(25)
    wd = HeatWatchdog(start=start, started_at=0)
    readings = [(t, status(25 + 0.6 * t, "S_Heat")) for t in range(0, 100)]
    assert run(wd, readings) is None
    assert wd.peak_rate_c_per_s == pytest.approx(0.6, abs=0.05)


def test_dry_kettle_heats_too_fast():
    wd = HeatWatchdog(start=status(25), started_at=0)
    assert run(wd, [(t, status(25 + 6 * t, "S_Heat")) for t in range(10)]) == "too_fast"


@pytest.mark.parametrize(
    ("bad", "reason"),
    [
        (status(None, "S_Off"), "lifted"),
        (status(40, "S_NoWater"), "no_water"),
        (status(40, "S_FAIL"), "fault"),
        (status(40, "S_Heat", uptime=5), "restarted"),
    ],
)
def test_watchdog_stops_on_events(bad, reason):
    wd = HeatWatchdog(start=status(25), started_at=0)
    assert run(wd, [(1, status(26, "S_Heat")), (2, bad)]) == reason


def test_no_rise_and_timeout():
    wd = HeatWatchdog(start=status(25), started_at=0)
    assert run(wd, [(t, status(25.5, "S_Heat")) for t in range(0, 120, 5)]) == "no_rise"
    wd = HeatWatchdog(start=status(25, target=100), started_at=0)
    slow = [(t, status(min(25 + 0.08 * t, 99), "S_Heat")) for t in range(0, 1000, 5)]
    assert run(wd, slow) == "timeout"


def test_water_estimate():
    assert estimate_water_litres(0.7) == pytest.approx(0.41, abs=0.01)
    assert estimate_water_litres(0) is None


BOIL = Path(__file__).parent / "fixtures" / "boil-120m-20261222.csv"


def boiled_at(wd, readings, boiling_point):
    for t, s in readings:
        assert wd.check(s, t) is None
        if wd.boiling(s, t, boiling_point):
            return t, s.temperature_c
    return None


def test_a_real_boil_is_noticed():
    """Recorded from a kettle set to 99.5 °C at 120 m: it boiled at 97.4-97.8 °C and never got there."""
    with BOIL.open() as f:
        rows = [(float(r["seconds"]), float(r["temperature_c"])) for r in csv.DictReader(f)]
    readings = [(t, status(c, "S_Heat", target=99.57)) for t, c in rows]
    wd = HeatWatchdog(start=readings[0][1], started_at=0)
    seconds, temp = boiled_at(wd, readings, boiling_point_c(120))
    assert 70 < seconds < 95  # the reading levels off about 75 s in
    assert temp > 97.4


@pytest.mark.parametrize(
    "readings",
    [
        pytest.param([(t, 60 + 0.4 * t) for t in range(95)], id="still climbing"),
        pytest.param([(t, 80.0) for t in range(60)], id="level, but far from boiling"),
        pytest.param([(t, 96 + max(0, t - 10) * 0.2) for t in range(25)], id="slow start with hot water"),
        pytest.param([(t, 96 + 0.05 * t) for t in range(70)], id="creeping up with a full kettle"),
    ],
)
def test_heating_is_not_mistaken_for_boiling(readings):
    wd = HeatWatchdog(start=status(readings[0][1]), started_at=0)
    assert boiled_at(wd, [(t, status(c, "S_Heat", target=100)) for t, c in readings], 100) is None


def test_holding_is_not_boiling():
    wd = HeatWatchdog(start=status(97), started_at=0)
    assert boiled_at(wd, [(t, status(97, "S_Hold", target=97)) for t in range(60)], 100) is None


@pytest.mark.parametrize(
    ("metres", "expected"),
    [(0, 100), (120, 99.57), (420, 98.49), (1500, 94.6), (3000, 89.2)],
)
def test_boiling_point_matches_the_kettle(metres, expected):
    assert boiling_point_c(metres) == pytest.approx(expected, abs=0.01)
