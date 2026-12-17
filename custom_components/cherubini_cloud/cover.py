"""Cover platform for Cherubini Cloud."""

from __future__ import annotations

from typing import Any

from homeassistant.components.cover import (
    ATTR_POSITION,
    CoverDeviceClass,
    CoverEntity,
    CoverEntityFeature,
)
from homeassistant.core import HomeAssistant, callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from . import CherubiniConfigEntry
from .api import CherubiniError
from .const import (
    CONF_DEVICES,
    CONF_KIND,
    CONF_PID,
    CONF_UID,
    CONF_VID,
    DEFAULT_PID,
    DEFAULT_VID,
    DOMAIN,
    KIND_AWNING,
    LEVEL_MAX,
    WIFI_PIDS,
)
from .coordinator import CherubiniCoordinator


async def async_setup_entry(
    hass: HomeAssistant, entry: CherubiniConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    """Set up covers from the configured motors."""
    coordinator = entry.runtime_data
    devices = entry.options.get(CONF_DEVICES, [])
    async_add_entities(CherubiniCover(coordinator, dev) for dev in devices)


class CherubiniCover(CoordinatorEntity[CherubiniCoordinator], CoverEntity):
    """A Cherubini Wi-Fi motor (awning or shutter)."""

    _attr_has_entity_name = True
    _attr_name = None
    _attr_supported_features = (
        CoverEntityFeature.OPEN | CoverEntityFeature.CLOSE | CoverEntityFeature.STOP | CoverEntityFeature.SET_POSITION
    )

    def __init__(self, coordinator: CherubiniCoordinator, device: dict[str, Any]) -> None:
        super().__init__(coordinator)
        self._uid: str = device[CONF_UID]
        self._pid: str = device.get(CONF_PID, DEFAULT_PID)
        self._vid: str = device.get(CONF_VID, DEFAULT_VID)
        self._awning = device.get(CONF_KIND, KIND_AWNING) == KIND_AWNING
        self._attr_unique_id = self._uid
        self._attr_device_class = CoverDeviceClass.AWNING if self._awning else CoverDeviceClass.SHUTTER
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, self._uid)},
            name=device.get("name") or ("Awning" if self._awning else "Shutter"),
            manufacturer="Cherubini",
            model=WIFI_PIDS.get(self._pid, f"Wi-Fi motor (pid {self._pid})"),
            serial_number=self._uid,
        )
        self._target: int | None = None  # HA position we are moving to
        self._direction: str | None = None  # "opening" / "closing"

    # Motor level 99 = rolled up. Awning: rolled up = closed. Shutter: rolled up = open.
    def _to_position(self, level: int) -> int:
        pct = round(level * 100 / LEVEL_MAX)
        return 100 - pct if self._awning else pct

    def _to_level(self, position: int) -> int:
        pct = 100 - position if self._awning else position
        return round(pct * LEVEL_MAX / 100)

    @property
    def available(self) -> bool:
        return super().available and self._uid in (self.coordinator.data or {})

    @property
    def current_cover_position(self) -> int | None:
        status = (self.coordinator.data or {}).get(self._uid)
        if status is None or status.level is None:
            return None
        return self._to_position(status.level)

    @property
    def is_closed(self) -> bool | None:
        pos = self.current_cover_position
        return None if pos is None else pos == 0

    @property
    def is_opening(self) -> bool:
        return self._direction == "opening"

    @property
    def is_closing(self) -> bool:
        return self._direction == "closing"

    @callback
    def _handle_coordinator_update(self) -> None:
        pos = self.current_cover_position
        if self._direction and pos is not None and self._target is not None and abs(pos - self._target) <= 1:
            self._direction = None
            self._target = None
            self.coordinator.motor_done(self._uid)
        elif self._direction and not self.coordinator.fast_polling:
            # Fast polling timed out: assume the motor has stopped.
            self._direction = None
            self._target = None
        super()._handle_coordinator_update()

    async def _move(self, position: int) -> None:
        current = self.current_cover_position
        self._target = position
        if current is None or position != current:
            self._direction = "opening" if current is None or position > current else "closing"
        try:
            await self.coordinator.api.set_level(self._uid, self._pid, self._vid, self._to_level(position))
        except CherubiniError as err:
            self._direction = None
            self._target = None
            self.async_write_ha_state()
            raise HomeAssistantError(f"Cherubini cloud error: {err}") from err
        self.async_write_ha_state()
        self.coordinator.start_fast_polling(self._uid)

    async def async_open_cover(self, **kwargs: Any) -> None:
        await self._move(100)

    async def async_close_cover(self, **kwargs: Any) -> None:
        await self._move(0)

    async def async_set_cover_position(self, **kwargs: Any) -> None:
        await self._move(int(kwargs[ATTR_POSITION]))

    async def async_stop_cover(self, **kwargs: Any) -> None:
        self._direction = None
        self._target = None
        try:
            await self.coordinator.api.stop(self._uid, self._pid, self._vid)
        except CherubiniError as err:
            raise HomeAssistantError(f"Cherubini cloud error: {err}") from err
        self.async_write_ha_state()
        # A few quick refreshes to pick up the final position.
        self.coordinator.motor_done(self._uid)
        self.coordinator.start_fast_polling(seconds=15)
