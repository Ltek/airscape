"""Async client for AirScape whole house fans with Gen2 controls.

The fan has a tiny web server: ``/fanspd.cgi`` returns the status as one XML-like tag per line,
and ``/fanspd.cgi?dir=N`` sends a command. It serves one request at a time and closes the
connection after every answer, so every request here goes through one lock: a poll never
overlaps a command, and a speed change (several presses in a row) is never cut by a poll.
"""

from __future__ import annotations

import asyncio
import logging
import re
from dataclasses import dataclass, field
from typing import Any

import aiohttp

_LOGGER = logging.getLogger(__name__)

# Commands understood by fanspd.cgi?dir=N
CMD_SPEED_UP = 1  # also starts the fan (doors open first)
CMD_ADD_HOUR = 2  # add one hour to the shut-off timer
CMD_SLOW_DOWN = 3  # never goes below 1
CMD_OFF = 4

# Tag in the reply -> our key. Keys are the ones the old integration used, so unique IDs stay.
STATUS_TAGS: dict[str, str] = {
    "fanspd": "fanspd",
    "doorinprocess": "doorinprocess",
    "timeremaining": "timeremaining",
    "macaddr": "macaddr",
    "ipaddr": "ipaddr",
    "model": "model",
    "softver": "softver",
    "interlock1": "interlock1",
    "interlock2": "interlock2",
    "cfm": "cfm",
    "power": "power",
    "inside": "house_temp",
    "attic": "attic_temp",
    "oa": "oa_temp",
    "dip_switches": "DIPS",
    "remote_switch": "switch2",
    "setpoint": "Setpoint",
}
INT_KEYS = {
    "fanspd",
    "doorinprocess",
    "timeremaining",
    "interlock1",
    "interlock2",
    "cfm",
    "power",
    "inside",
    "attic",
    "oa",
    "setpoint",
}
REQUIRED_KEYS = ("fanspd", "macaddr", "model")

# Speeds per model, from the old airscape library. Anything else is 1-10.
MAX_SPEED_BY_MODEL = {"1.7WHF": 2, "3.5eWHF": 7, "4.4eWHF": 6}
DEFAULT_MAX_SPEED = 10

# Pause after a press before reading the result (the controller needs a moment), and how
# often to look while the doors open.
STEP_DELAY = 0.75
DOOR_POLL_INTERVAL = 1.0

# The controller reports this for a temperature probe that isn't fitted.
NO_SENSOR_VALUES = {-99, 999}


class AirscapeError(Exception):
    """Talking to the fan failed."""


class AirscapeConnectionError(AirscapeError):
    """The fan could not be reached or did not answer in time."""


class AirscapeResponseError(AirscapeError):
    """The fan answered with something we could not read."""


def parse_status(text: str) -> dict[str, Any]:
    """Read the fan's status reply. Missing tags become None; required ones raise."""
    data: dict[str, Any] = {}
    for key, tag in STATUS_TAGS.items():
        match = re.search(rf"<{re.escape(tag)}>(.*?)</{re.escape(tag)}>", text, re.S)
        if match is None:
            data[key] = None
            continue
        value: Any = match.group(1).strip()
        if key in INT_KEYS:
            try:
                value = int(float(value))
            except ValueError:
                value = None
        data[key] = value
    missing = [k for k in REQUIRED_KEYS if data.get(k) in (None, "")]
    if missing:
        raise AirscapeResponseError(f"Fan reply is missing {', '.join(missing)}")
    for key in ("inside", "attic", "oa"):
        if data[key] in NO_SENSOR_VALUES:
            data[key] = None
    return data


@dataclass
class AirscapeClient:
    """One fan."""

    session: aiohttp.ClientSession
    host: str
    timeout: float = 10.0
    # How long to wait for the doors to open after starting the fan.
    door_timeout: float = 90.0
    max_speed_override: int | None = None
    _lock: asyncio.Lock = field(default_factory=asyncio.Lock, init=False, repr=False)
    data: dict[str, Any] = field(default_factory=dict, init=False)

    @property
    def url(self) -> str:
        """Status/command URL."""
        return f"http://{self.host}/fanspd.cgi"

    @property
    def max_speed(self) -> int:
        """Highest speed of this model."""
        if self.max_speed_override:
            return self.max_speed_override
        return MAX_SPEED_BY_MODEL.get(str(self.data.get("model") or ""), DEFAULT_MAX_SPEED)

    async def _get(self, params: dict[str, Any] | None = None) -> dict[str, Any]:
        """One request. Caller holds the lock."""
        try:
            async with asyncio.timeout(self.timeout):
                async with self.session.get(
                    self.url, params=params, headers={"Connection": "close"}
                ) as resp:
                    resp.raise_for_status()
                    text = await resp.text(errors="replace")
        except (TimeoutError, aiohttp.ClientError) as err:
            raise AirscapeConnectionError(
                f"{self.host}: {type(err).__name__} {err}".strip()
            ) from err
        self.data = parse_status(text)
        return self.data

    async def _status(self) -> dict[str, Any]:
        return await self._get()

    async def _command(self, cmd: int) -> dict[str, Any]:
        """Send a command, then read the status (the command reply is not reliable)."""
        try:
            await self._get({"dir": cmd})
        except AirscapeResponseError:
            pass
        await asyncio.sleep(STEP_DELAY)
        return await self._status()

    async def async_get_status(self) -> dict[str, Any]:
        """Poll the fan."""
        async with self._lock:
            return await self._status()

    async def async_turn_off(self) -> dict[str, Any]:
        """Turn the fan off."""
        async with self._lock:
            return await self._command(CMD_OFF)

    async def async_add_hour(self) -> dict[str, Any]:
        """Add an hour to the timer."""
        async with self._lock:
            return await self._command(CMD_ADD_HOUR)

    async def async_speed_up(self) -> dict[str, Any]:
        """One step faster (starts the fan when it is off)."""
        async with self._lock:
            return await self._command(CMD_SPEED_UP)

    async def async_slow_down(self) -> dict[str, Any]:
        """One step slower; the fan never goes below 1."""
        async with self._lock:
            return await self._command(CMD_SLOW_DOWN)

    async def async_set_speed(self, target: int) -> dict[str, Any]:
        """Go to speed `target` (0 = off), checking the result after every press."""
        target = max(0, min(int(target), self.max_speed))
        async with self._lock:
            data = await self._status()
            if target == 0:
                if data["fanspd"]:
                    data = await self._command(CMD_OFF)
                return data
            if not data["fanspd"]:
                data = await self._start()
            stalls = 0
            for _ in range(self.max_speed * 2 + 2):
                current = data["fanspd"]
                if current == target:
                    return data
                data = await self._command(CMD_SPEED_UP if target > current else CMD_SLOW_DOWN)
                if data["fanspd"] == current:
                    stalls += 1
                    if stalls >= 2:
                        break
                else:
                    stalls = 0
            if data["fanspd"] != target:
                raise AirscapeError(
                    f"Fan stopped at speed {data['fanspd']} on the way to {target}"
                )
            return data

    async def _start(self) -> dict[str, Any]:
        """Start the fan and wait for the doors; it reports speed 0 until they are open."""
        data = await self._command(CMD_SPEED_UP)
        waited = 0.0
        while not data["fanspd"]:
            if waited >= self.door_timeout:
                raise AirscapeError(
                    f"Fan did not start within {int(self.door_timeout)} s (doors still opening?)"
                )
            await asyncio.sleep(DOOR_POLL_INTERVAL)
            waited += max(DOOR_POLL_INTERVAL, 0.05)
            data = await self._status()
        return data
