"""The MCP server, driven through an in-memory MCP client against the simulated kettle."""

import asyncio

import pytest

pytest.importorskip("mcp")

from mcp import Client  # noqa: E402

from stagg_ekg_pro import Kettle, WatchdogLimits  # noqa: E402
from stagg_ekg_pro.mcp_server import build_server  # noqa: E402


def connect(fake):
    """An in-memory MCP client for a server pointed at the simulated kettle.

    Opened inside each test (not in a fixture): the client's task scope must open and close in the
    same task.
    """
    fast = WatchdogLimits(max_rise_c_per_s=1000)  # the simulator heats 20x faster than real time
    return Client(build_server(lambda: Kettle(fake.host, min_interval=0.05), limits=fast))


async def call(client, tool, **args):
    result = await client.call_tool(tool, args)
    return result


async def test_lists_the_tools(fake):
    async with connect(fake) as mcp_client:
        names = {t.name for t in (await mcp_client.list_tools()).tools}
        assert names == {
            "kettle_status",
            "kettle_settings",
            "heat_kettle",
            "stop_kettle",
            "change_setting",
            "sync_kettle_clock",
        }


async def test_status_and_settings(fake):
    async with connect(fake) as mcp_client:
        status = (await call(mcp_client, "kettle_status")).structured_content
        assert status["on_base"] and status["state"] == "S_Off" and status["water"] == "unknown"
        settings = (await call(mcp_client, "kettle_settings")).structured_content
        assert settings["hold_minutes"] == 15 and settings["units"] == "C"


async def test_heat_needs_water_confirmed(fake):
    async with connect(fake) as mcp_client:
        result = await call(mcp_client, "heat_kettle", target_c=60, water_confirmed=False)
        assert result.is_error and "water" in result.content[0].text
        assert fake.state == "S_Off"


async def test_heat_runs_in_the_background_and_reports(fake):
    async with connect(fake) as mcp_client:
        result = await call(mcp_client, "heat_kettle", target_c=50, water_confirmed=True)
        assert not result.is_error and result.structured_content["heating"] is True
        assert fake.state == "S_Heat"
        for _ in range(200):
            status = (await call(mcp_client, "kettle_status")).structured_content
            if status["last_heat"]["state"] != "heating":
                break
            await asyncio.sleep(0.1)
        assert status["last_heat"]["state"] == "reached"
        assert status["water"] == "present"


async def test_refusal_is_reported_and_nothing_is_sent(fake):
    async with connect(fake) as mcp_client:
        fake.on_base = False
        result = await call(mcp_client, "heat_kettle", target_c=60, water_confirmed=True)
        assert result.is_error and "off its base" in result.content[0].text
        assert fake.state == "S_Off"


async def test_stop(fake):
    async with connect(fake) as mcp_client:
        await call(mcp_client, "heat_kettle", target_c=95, water_confirmed=True)
        result = await call(mcp_client, "stop_kettle")
        assert not result.is_error and not result.structured_content["heating"]
        assert fake.state == "S_Off"
        status = (await call(mcp_client, "kettle_status")).structured_content
        assert status["last_heat"]["state"] == "stopped" and not status["last_heat"]["watching"]


@pytest.mark.parametrize(
    ("setting", "value", "field", "expected"),
    [
        ("hold_minutes", "30", "hold_minutes", 30),
        ("units", "F", "units", "F"),
        ("pre_boil", "on", "pre_boil", True),
        ("chime_volume", "2", "chime_volume", 2),
    ],
)
async def test_change_setting(fake, setting, value, field, expected):
    async with connect(fake) as mcp_client:
        result = await call(mcp_client, "change_setting", setting=setting, value=value)
        assert not result.is_error and result.structured_content[field] == expected


@pytest.mark.parametrize(
    ("setting", "value"), [("hold_minutes", "20"), ("target_c", "120"), ("pre_boil", "maybe")]
)
async def test_invalid_settings_are_refused(fake, setting, value):
    async with connect(fake) as mcp_client:
        before = fake.requests_served
        result = await call(mcp_client, "change_setting", setting=setting, value=value)
        assert result.is_error
        assert fake.requests_served == before
