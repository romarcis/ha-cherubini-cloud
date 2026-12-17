"""Data coordinator for Cherubini Cloud."""

from __future__ import annotations

import logging
from datetime import timedelta

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, callback
from homeassistant.exceptions import ConfigEntryAuthFailed
from homeassistant.helpers.event import async_call_later
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .api import CherubiniAuthError, CherubiniCloud, CherubiniError, MotorStatus
from .const import DOMAIN, FAST_SCAN_INTERVAL_SECONDS, FAST_SCAN_MAX_SECONDS, SCAN_INTERVAL_SECONDS

_LOGGER = logging.getLogger(__name__)


class CherubiniCoordinator(DataUpdateCoordinator[dict[str, MotorStatus]]):
    """Polls the cloud; polls faster while a motor is moving."""

    config_entry: ConfigEntry

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry, api: CherubiniCloud) -> None:
        super().__init__(
            hass,
            _LOGGER,
            config_entry=entry,
            name=DOMAIN,
            update_interval=timedelta(seconds=SCAN_INTERVAL_SECONDS),
        )
        self.api = api
        self._fast_remaining = 0
        self._fast_unsub = None
        self._moving: set[str] = set()

    async def _async_update_data(self) -> dict[str, MotorStatus]:
        try:
            return await self.api.get_status()
        except CherubiniAuthError as err:
            raise ConfigEntryAuthFailed(str(err)) from err
        except CherubiniError as err:
            raise UpdateFailed(str(err)) from err

    @property
    def fast_polling(self) -> bool:
        """True while the fast refresh loop is running."""
        return self._fast_remaining > 0

    @callback
    def start_fast_polling(self, uid: str | None = None, seconds: int = FAST_SCAN_MAX_SECONDS) -> None:
        """Refresh every few seconds for a while after a command."""
        if uid:
            self._moving.add(uid)
        self._fast_remaining = max(self._fast_remaining, seconds // FAST_SCAN_INTERVAL_SECONDS)
        if self._fast_unsub is None:
            self._schedule_fast()

    @callback
    def motor_done(self, uid: str) -> None:
        """A motor reached its target; stop fast polling when none is moving."""
        self._moving.discard(uid)
        if not self._moving:
            self.stop_fast_polling()

    @callback
    def stop_fast_polling(self) -> None:
        """Stop the fast refresh loop."""
        self._fast_remaining = 0
        self._moving.clear()
        if self._fast_unsub is not None:
            self._fast_unsub()
            self._fast_unsub = None

    @callback
    def _schedule_fast(self) -> None:
        self._fast_unsub = async_call_later(self.hass, FAST_SCAN_INTERVAL_SECONDS, self._fast_tick)

    async def _fast_tick(self, _now) -> None:
        self._fast_unsub = None
        if self._fast_remaining <= 0:
            return
        self._fast_remaining -= 1
        await self.async_refresh()
        if self._fast_remaining > 0:
            self._schedule_fast()
