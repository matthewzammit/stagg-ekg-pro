"""End-to-end tests against the simulated kettle in stagg_ekg_pro.fake."""

import asyncio
import time

import pytest
from aiohttp.test_utils import TestServer

from stagg_ekg_pro import ClockMode, Kettle, LostContactError, SafetyError, SafetyStop, Units, WatchdogLimits
from stagg_ekg_pro.fake import FakeKettle

FAST = 0.05  # request spacing for tests; the real default is 1 s


@pytest.fixture
async def fake():
    kettle = FakeKettle(time_scale=20, burst_limit=1000)  # tests run 20x faster than real pacing
    server = TestServer(kettle.app())
    await server.start_server()
    kettle.host = f"127.0.0.1:{server.port}"
    yield kettle
    await server.close()


@pytest.fixture
async def client(fake):
    async with Kettle(fake.host, min_interval=FAST) as kettle:
        yield kettle


async def test_status_and_settings(client, fake):
    s = await client.status()
    assert s.on_base and s.state.value == "S_Off" and s.target_c == pytest.approx(85, abs=0.01)
    settings = await client.settings()
    assert settings.hold_minutes == 15 and settings.units is Units.CELSIUS


async def test_firmware_check(client):
    assert (await client.check_firmware()).version == "1.2.28"


async def test_settings_writes_are_verified(client, fake):
    assert (await client.set_hold(30)).hold_minutes == 30
    assert (await client.set_chime(0)).chime_volume == 0
    assert (await client.set_units(Units.FAHRENHEIT)).units is Units.FAHRENHEIT
    assert (await client.set_pre_boil(True)).pre_boil
    assert (await client.set_altitude(425)).altitude_m == 420  # 30 m steps
    assert (await client.set_clock_mode(ClockMode.ANALOG)).clock_mode is ClockMode.ANALOG
    s = await client.set_clock(7, 59)
    assert (s.clock_hour, s.clock_minute) in {(7, 59), (8, 0)}
    assert (await client.set_target(85.5)).target_c == pytest.approx(85.5, abs=0.6)
    assert fake.target_f == 186


@pytest.mark.parametrize(
    ("method", "value"),
    [("set_hold", 20), ("set_chime", 11), ("set_altitude", 4000), ("set_target", 30), ("set_target", 101)],
)
async def test_invalid_settings_never_reach_the_kettle(client, fake, method, value):
    before = fake.requests_served
    with pytest.raises(SafetyError):
        await getattr(client, method)(value)
    assert fake.requests_served == before


async def test_heat_to_target(client, fake):
    result = await client.heat(50, limits=WatchdogLimits(max_rise_c_per_s=1000))
    assert result.status.temperature_c >= 49.5
    assert fake.state in ("S_Hold", "S_Heat")


async def test_refuses_to_start_off_base(client, fake):
    fake.on_base = False
    with pytest.raises(SafetyError, match="off its base"):
        await client.heat(60)
    assert fake.state == "S_Off"


async def test_dry_kettle_is_stopped(fake):
    fake.water_litres = 0.0
    fake.time_scale = 1
    async with Kettle(fake.host, min_interval=0.2) as client:
        with pytest.raises(SafetyStop) as stop:
            await client.heat(90)
    assert stop.value.reason in {"too_fast", "no_water"}
    assert fake.state in ("S_Off", "S_NoWater")


async def test_lifting_mid_heat_stops(client, fake):
    def lift(_status):
        fake.on_base = False

    with pytest.raises(SafetyStop) as stop:
        await client.heat(95, limits=WatchdogLimits(max_rise_c_per_s=1000), on_update=lift)
    assert stop.value.reason == "lifted"


def _drop_wifi_once(fake, *, at_c: float, for_s: float | None):
    """on_update hook: take the fake kettle offline once it passes at_c, back online after for_s."""

    def hook(status):
        if fake.offline or status.temperature_c < at_c or getattr(hook, "done", False):
            return
        hook.done = True
        fake.offline = True
        if for_s is not None:
            asyncio.get_running_loop().call_later(for_s, setattr, fake, "offline", False)

    return hook


async def test_heat_rides_out_a_short_outage(client, fake):
    # Seen on the real kettle: it rejoined Wi-Fi mid-heat and was unreachable for a while.
    hook = _drop_wifi_once(fake, at_c=30, for_s=2.5)
    limits = WatchdogLimits(max_rise_c_per_s=1000, lost_contact_after_s=10)
    result = await client.heat(50, limits=limits, on_update=hook)
    assert hook.done
    assert result.status.temperature_c >= 49.5


async def test_heat_gives_up_after_a_long_outage(client, fake):
    hook = _drop_wifi_once(fake, at_c=30, for_s=None)
    limits = WatchdogLimits(max_rise_c_per_s=1000, lost_contact_after_s=2)
    with pytest.raises(LostContactError) as lost:
        await client.heat(95, limits=limits, on_update=hook)
    assert lost.value.status.temperature_c >= 30  # the last reading before contact was lost
    assert fake.state == "S_Heat"  # nothing could switch it off: the error says so


async def test_pacing_keeps_the_kettle_from_rebooting(fake):
    fake.burst_limit = 3
    async with Kettle(fake.host, min_interval=0.4) as client:
        started = time.monotonic()
        for _ in range(5):
            await client.status()
        assert time.monotonic() - started >= 1.5
    assert fake.reboots == 0


async def test_disable_schedule(client, fake):
    fake.schedule_enabled = True
    assert not (await client.disable_schedule()).schedule.enabled
