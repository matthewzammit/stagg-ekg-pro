import pytest

from stagg_ekg_pro.errors import SafetyError
from stagg_ekg_pro.models import State, Status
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
