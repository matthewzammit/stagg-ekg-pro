"""The water guess: what the kettle's history says about whether it has water."""

import pytest

from stagg_ekg_pro import Kettle, SafetyError, SafetyStop, WatchdogLimits, Water, WaterTracker
from stagg_ekg_pro.models import State, Status


def status(on_base=True, state=State.OFF):
    return Status(
        temperature_c=40.0 if on_base else None,
        target_c=85.0,
        state=state,
        raw_state=state.value,
        heater_pwm=-10,
        uptime_ms=1000,
    )


def test_starts_unknown():
    assert WaterTracker().state is Water.UNKNOWN


def test_normal_heat_means_present_until_lifted():
    tracker = WaterTracker()
    tracker.heated(0.6)
    assert (tracker.state, tracker.estimate_l) == (Water.PRESENT, 0.6)
    tracker.observe(status())  # sitting on the base: still there
    assert tracker.state is Water.PRESENT
    tracker.check_can_heat()
    tracker.observe(status(on_base=False))
    assert (tracker.state, tracker.estimate_l) == (Water.UNKNOWN, None)


@pytest.mark.parametrize("reason", ["no_water", "too_fast"])
def test_dry_stop_blocks_heating_until_lifted(reason):
    tracker = WaterTracker()
    tracker.stopped(reason)
    assert tracker.state is Water.LIKELY_EMPTY
    tracker.observe(status())
    with pytest.raises(SafetyError, match="refill"):
        tracker.check_can_heat()
    tracker.observe(status(on_base=False))
    tracker.observe(status())
    assert tracker.state is Water.UNKNOWN
    tracker.check_can_heat()


def test_firmware_no_water_state_means_likely_empty():
    tracker = WaterTracker()
    tracker.observe(status(state=State.NO_WATER))
    assert tracker.state is Water.LIKELY_EMPTY


@pytest.mark.parametrize("reason", ["no_rise", "timeout", "fault", "restarted"])
def test_other_stops_leave_the_guess_alone(reason):
    tracker = WaterTracker()
    tracker.heated(0.5)
    tracker.stopped(reason)
    assert tracker.state is Water.PRESENT


async def test_kettle_tracks_water_through_heats(fake):
    async with Kettle(fake.host, min_interval=0.05) as kettle:
        result = await kettle.heat(50, limits=WatchdogLimits(max_rise_c_per_s=1000))
        assert kettle.water.state is Water.PRESENT
        assert kettle.water.estimate_l == result.water_estimate_l


async def test_kettle_refuses_to_reheat_after_a_dry_stop(fake):
    fake.water_litres = 0.0
    fake.time_scale = 1
    async with Kettle(fake.host, min_interval=0.2) as kettle:
        with pytest.raises(SafetyStop):
            await kettle.heat(90)
        assert kettle.water.state is Water.LIKELY_EMPTY
        fake.state = "S_Off"
        before = fake.requests_served
        with pytest.raises(SafetyError, match="refill"):
            await kettle.heat(90)
        assert fake.state == "S_Off"
        assert fake.requests_served - before == 2  # two status reads, no command sent

        fake.on_base = False  # lift it, refill it, put it back
        await kettle.status()
        fake.water_litres, fake.on_base = 0.6, True
        await kettle.status()
        assert kettle.water.state is Water.UNKNOWN
