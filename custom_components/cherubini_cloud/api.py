"""Minimal async client for the Cherubini cloud (chcloud.it).

The protocol was derived from the official BT Remote / Cherubini Meta app.
It is not documented or supported by Cherubini and may change at any time.
"""

from __future__ import annotations

import asyncio
import json
import logging
from dataclasses import dataclass
from typing import Any

import aiohttp

from .const import (
    APP_ID,
    BASE_URL,
    CMD_GET_LEVEL,
    CMD_GO_TO_LEVEL,
    CMD_STOP,
    LEVEL_MAX,
    LEVEL_PARAM,
)

_LOGGER = logging.getLogger(__name__)

TIMEOUT = aiohttp.ClientTimeout(total=60)


class CherubiniError(Exception):
    """Generic cloud error."""


class CherubiniAuthError(CherubiniError):
    """Invalid credentials."""


@dataclass
class MotorStatus:
    """Status of one motor as reported by the cloud."""

    uid: str
    level: int | None
    target: int | None
    updated: int | None


class CherubiniCloud:
    """Session against chcloud.it."""

    def __init__(self, session: aiohttp.ClientSession, username: str, password: str) -> None:
        self._session = session
        self._username = username
        self._password = password
        self._token: str | None = None
        self.home_id: str | None = None
        self.user_info: dict[str, Any] = {}
        self._lock = asyncio.Lock()

    async def _post(self, path: str, body: dict[str, Any], auth: bool = True) -> Any:
        headers = {"Content-Type": "application/json", "Accept": "application/json", "appId": APP_ID}
        if auth:
            if self._token is None:
                await self.login()
            headers["Authorization"] = self._token or ""
        try:
            async with self._session.post(BASE_URL + path, json=body, headers=headers, timeout=TIMEOUT) as resp:
                text = await resp.text()
                if resp.status in (401, 403):
                    raise CherubiniAuthError(f"HTTP {resp.status}")
                if resp.status >= 400:
                    raise CherubiniError(f"HTTP {resp.status} on {path}")
        except (aiohttp.ClientError, asyncio.TimeoutError) as err:
            raise CherubiniError(f"Connection error on {path}: {err}") from err
        if not text:
            return None
        try:
            return json.loads(text)
        except ValueError:
            return text

    async def login(self) -> dict[str, Any]:
        """Log in and store the session token.

        The cloud keeps a single session per account: logging in here signs
        the official app out (and vice versa).
        """
        body = {
            "uriAPI": "/register/login",
            "uriData": {"usrname": self._username, "passwd": self._password, "email": ""},
        }
        data = await self._post("/api/zCmd/login", body, auth=False)
        if not isinstance(data, dict) or not data.get("widToken"):
            raise CherubiniAuthError("Login rejected")
        self._token = data["widToken"]
        self.home_id = data.get("hid")
        self.user_info = {k: data.get(k) for k in ("firstName", "lastName", "gatewayId", "hid")}
        return data

    async def _call(self, path: str, body: dict[str, Any]) -> Any:
        """Authenticated call; logs in again once if the session was dropped."""
        async with self._lock:
            try:
                return await self._post(path, body)
            except CherubiniAuthError:
                self._token = None
                await self.login()
                return await self._post(path, body)

    async def get_changes(self) -> list[dict[str, Any]]:
        """Return the dashboard status list."""
        data = await self._call("/api/lCmd/getAllDashboardChanges", {"b": 0})
        if not isinstance(data, list):
            # An expired session answers with an empty body: log in again once.
            async with self._lock:
                self._token = None
                await self.login()
                data = await self._post("/api/lCmd/getAllDashboardChanges", {"b": 0})
        if not isinstance(data, list):
            raise CherubiniError("Unexpected status answer from the cloud")
        return data

    async def get_status(self) -> dict[str, MotorStatus]:
        """Return the latest level of every motor found, keyed by uid."""
        result: dict[str, MotorStatus] = {}
        for item in await self.get_changes():
            desc = item.get("if_desc") if isinstance(item, dict) else None
            if not isinstance(desc, dict):
                continue
            ifd = str(desc.get("if_desc", ""))
            status = desc.get("statusData") or {}
            if not ifd.endswith("_0_1") or status.get("param_id") != LEVEL_PARAM:
                continue
            if "curr_value" not in status:
                continue
            uid = ifd[: -len("_0_1")]
            old = result.get(uid)
            if old and (old.updated or 0) > (status.get("utime") or 0):
                continue
            result[uid] = MotorStatus(
                uid=uid,
                level=_clamp(status.get("curr_value")),
                target=_clamp(status.get("target_value")),
                updated=status.get("utime"),
            )
        return result

    def _device(self, uid: str, pid: str, vid: str) -> dict[str, str]:
        return {"pid": pid, "vid": vid, "uid": uid, "hid": self.home_id or ""}

    async def _command(self, uid: str, pid: str, vid: str, data: list[int]) -> None:
        if self.home_id is None:
            async with self._lock:
                await self.login()
        await self._call(
            "/api/wifi/deviceControlCommand",
            {"cmdName": "zrxSerial", "uriData": {"cmdData": data}, "deviceData": self._device(uid, pid, vid)},
        )

    async def set_level(self, uid: str, pid: str, vid: str, level: int) -> None:
        """Move to motor level 0..99."""
        await self._command(uid, pid, vid, [CMD_GO_TO_LEVEL, LEVEL_PARAM, _clamp(level) or 0])

    async def stop(self, uid: str, pid: str, vid: str) -> None:
        """Stop the motor."""
        await self._command(uid, pid, vid, [CMD_STOP, LEVEL_PARAM])

    async def request_level(self, uid: str, pid: str, vid: str) -> None:
        """Ask the motor to report its level."""
        await self._command(uid, pid, vid, [CMD_GET_LEVEL, LEVEL_PARAM])


def _clamp(value: Any) -> int | None:
    try:
        return max(0, min(LEVEL_MAX, int(value)))
    except (TypeError, ValueError):
        return None
