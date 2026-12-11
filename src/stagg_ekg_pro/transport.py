"""HTTP access to the kettle, paced so its small web server is never flooded.

Every request goes through one lock: one request at a time, at least `min_interval` seconds apart.
Only four request shapes exist, so nothing in this library can probe other paths on the kettle.
Reads may be retried once; writes and commands are never retried.
"""

from __future__ import annotations

import asyncio
import time

import aiohttp
from yarl import URL

from .errors import InvalidResponseError, KettleConnectionError, KettleTimeoutError

STATUS_PATH = "/temp"
SETTINGS_PATH = "/api?i=0,p=0,d=0,t=3,s=1"
ROOT_PATH = "/"
CLI_PATH = "/cli"

DEFAULT_MIN_INTERVAL = 1.0
"""Seconds between requests. The kettle's web server has rebooted under rapid requests; 1 s is safe."""
DEFAULT_TIMEOUT = 6.0


class HttpTransport:
    def __init__(
        self,
        host: str,
        *,
        session: aiohttp.ClientSession | None = None,
        min_interval: float = DEFAULT_MIN_INTERVAL,
        timeout: float = DEFAULT_TIMEOUT,
        port: int = 80,
    ) -> None:
        if not host or any(c in host for c in "/?#@ "):
            raise ValueError(f"Invalid kettle host: {host!r}")
        self.base = f"http://{host}" if port == 80 else f"http://{host}:{port}"
        self._session = session
        self._own_session = session is None
        self._lock = asyncio.Lock()
        self._last = 0.0
        self.min_interval = min_interval
        self.timeout = aiohttp.ClientTimeout(total=timeout)

    async def close(self) -> None:
        if self._own_session and self._session is not None:
            await self._session.close()
            self._session = None

    def _get_session(self) -> aiohttp.ClientSession:
        if self._session is None:
            self._session = aiohttp.ClientSession()
        return self._session

    async def _request(self, method: str, path_and_query: str, body: bytes | None = None) -> bytes:
        url = URL(self.base + path_and_query, encoded=True)
        async with self._lock:
            wait = self._last + self.min_interval - time.monotonic()
            if wait > 0:
                await asyncio.sleep(wait)
            try:
                async with self._get_session().request(method, url, data=body, timeout=self.timeout) as resp:
                    payload = await resp.read()
                    if resp.status != 200:
                        raise InvalidResponseError(f"{method} {path_and_query} returned HTTP {resp.status}")
                    return payload
            except TimeoutError as err:
                raise KettleTimeoutError(f"Kettle at {self.base} did not answer in time") from err
            except aiohttp.ClientError as err:
                raise KettleConnectionError(f"Cannot reach kettle at {self.base}: {err}") from err
            finally:
                self._last = time.monotonic()

    async def _read(self, path: str) -> bytes:
        try:
            return await self._request("GET", path)
        except KettleConnectionError:
            return await self._request("GET", path)  # one retry; the lock keeps the pacing

    async def get_status_json(self) -> str:
        return (await self._read(STATUS_PATH)).decode(errors="replace")

    async def get_settings_record(self) -> bytes:
        return await self._read(SETTINGS_PATH)

    async def get_root_page(self) -> str:
        return (await self._read(ROOT_PATH)).decode(errors="replace")

    async def post_settings_record(self, record: bytes) -> None:
        reply = await self._request("POST", SETTINGS_PATH, record)
        if reply.strip() != b"OK":
            raise InvalidResponseError(f"Settings write answered {reply[:40]!r}, expected OK")

    async def send_cli(self, command: str) -> None:
        """Send a console command. Callers must validate it first (see safety.check_command).

        Firmware 1.2.26+ runs the command but returns no output, so success is confirmed by reading
        status or settings afterwards.
        """
        words = command.split(" ")
        encoded = "+".join(URL.build(query={"x": w}).raw_query_string[2:] for w in words)
        await self._request("GET", f"{CLI_PATH}?cmd={encoded}")
