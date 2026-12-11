"""Shared fixtures: a simulated kettle on a local port, and a client for it."""

import pytest
from aiohttp.test_utils import TestServer

from stagg_ekg_pro import Kettle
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
