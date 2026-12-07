"""Request layer for one Nefit Easy thermostat that is connected to the Router.

No Home Assistant imports.
"""
from __future__ import annotations

import asyncio
import base64
import hashlib
import json
import logging
from collections.abc import Callable
from datetime import datetime
from typing import Any

from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes

from .xmpp import LocalContact, Router

# Key derivation constant of the Nefit Easy, as published in robertklep/bosch-xmpp.
MAGIC = bytes.fromhex("58f18d70f667c9c79ef7de435bf0f9b1553bbb6e61816212ab80e5b0d351fbb1")
USER_AGENT = "NefitEasy"
REQUEST_TIMEOUT = 8
ATTEMPTS = 3

_LOGGER = logging.getLogger(__name__)


def format_clock(local: datetime) -> str:
    """Format local wall-clock time for a write to /gateway/time/current.

    The thermostat accepts only this form. It rejects a UTC offset or a
    weekday, although it reports both when the resource is read.
    """
    return f"{local:%Y-%m-%dT%H:%M:%S}"


def parse_clock(value: str) -> datetime | None:
    """Return the wall-clock time from a value such as 2026-01-31T12:00:00+00:00 Sa."""
    try:
        return datetime.strptime(value[:19], "%Y-%m-%dT%H:%M:%S")
    except (TypeError, ValueError):
        return None


class NefitError(Exception):
    """A request to the thermostat failed."""


class NefitOffline(NefitError):
    """The thermostat is not connected."""


class NefitGateway:
    def __init__(self, router: Router, serial: str, access_key: str, password: str) -> None:
        self.router = router
        self.serial = serial
        self._key = (
            hashlib.md5(access_key.encode() + MAGIC).digest()
            + hashlib.md5(MAGIC + password.encode()).digest()
        )
        self._lock = asyncio.Lock()
        self._pending: asyncio.Future[tuple[int, str]] | None = None
        self._state_listeners: list[Callable[[bool], None]] = []
        router.register(serial, LocalContact(self._on_message, self._on_state))

    def close(self) -> None:
        self.router.unregister(self.serial)

    @property
    def connected(self) -> bool:
        return self.router.is_connected(self.serial)

    def add_state_listener(self, listener: Callable[[bool], None]) -> None:
        self._state_listeners.append(listener)

    def _on_state(self, connected: bool) -> None:
        if not connected and self._pending is not None and not self._pending.done():
            self._pending.set_exception(NefitOffline("thermostat disconnected"))
        for listener in self._state_listeners:
            listener(connected)

    def _on_message(self, body: str) -> None:
        head, _, payload = body.replace("\r", "").partition("\n\n")
        parts = head.split(" ", 2)
        if len(parts) < 2 or not parts[0].startswith("HTTP/") or not parts[1].isdigit():
            _LOGGER.debug("Ignored a message that is not a response: %.60r", head)
            return
        if self._pending is not None and not self._pending.done():
            self._pending.set_result((int(parts[1]), payload.strip()))

    def _crypt(self, data: bytes, encrypt: bool) -> bytes:
        data += b"\0" * (-len(data) % 16)
        cipher = Cipher(algorithms.AES(self._key), modes.ECB())  # noqa: S305 - fixed by the device
        op = cipher.encryptor() if encrypt else cipher.decryptor()
        return op.update(data) + op.finalize()

    async def _exchange(self, request: str) -> tuple[int, str]:
        """Send one request and wait for the next response. Caller holds the lock."""
        self._pending = asyncio.get_running_loop().create_future()
        try:
            if not self.router.send(self.serial, request):
                raise NefitOffline("thermostat is not connected")
            async with asyncio.timeout(REQUEST_TIMEOUT):
                return await self._pending
        finally:
            self._pending = None

    async def get(self, uri: str) -> dict[str, Any]:
        """Read a resource. Return the decoded JSON object."""
        request = f"GET {uri} HTTP/1.1\nUser-Agent: {USER_AGENT}\n\n"
        async with self._lock:
            for attempt in range(ATTEMPTS):
                try:
                    status, payload = await self._exchange(request)
                except TimeoutError:
                    continue
                if status != 200:
                    raise NefitError(f"GET {uri}: HTTP {status}")
                try:
                    data = json.loads(self._crypt(base64.b64decode(payload), False).rstrip(b"\0"))
                except (ValueError, UnicodeDecodeError) as err:
                    raise NefitError(
                        f"GET {uri}: cannot decrypt the response; check the access key and the password"
                    ) from err
                # Responses carry no request id. A late response to an earlier,
                # timed-out request is recognised by its resource id.
                if isinstance(data, dict) and data.get("id") not in (None, uri):
                    _LOGGER.debug("Dropped a stale response for %s while waiting for %s", data.get("id"), uri)
                    continue
                return data
            raise NefitError(f"GET {uri}: no response after {ATTEMPTS} attempts")

    async def put(self, uri: str, value: Any) -> None:
        """Write a resource value."""
        plain = json.dumps({"value": value}, separators=(",", ":")).encode()
        payload = base64.b64encode(self._crypt(plain, True)).decode()
        request = (
            f"PUT {uri} HTTP/1.1\nContent-Type: application/json\n"
            f"Content-Length: {len(payload)}\nUser-Agent: {USER_AGENT}\n\n{payload}"
        )
        async with self._lock:
            try:
                status, _ = await self._exchange(request)
            except TimeoutError as err:
                raise NefitError(f"PUT {uri}: no response") from err
            if status >= 300:
                raise NefitError(f"PUT {uri}: HTTP {status}")
