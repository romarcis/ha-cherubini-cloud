"""Cherubini Cloud integration (BT Remote / Cherubini Meta Wi-Fi motors)."""

from __future__ import annotations

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_PASSWORD, CONF_USERNAME, Platform
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryAuthFailed, ConfigEntryNotReady
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .api import CherubiniAuthError, CherubiniCloud, CherubiniError
from .coordinator import CherubiniCoordinator

PLATFORMS = [Platform.COVER]

type CherubiniConfigEntry = ConfigEntry[CherubiniCoordinator]


async def async_setup_entry(hass: HomeAssistant, entry: CherubiniConfigEntry) -> bool:
    """Set up from a config entry."""
    api = CherubiniCloud(async_get_clientsession(hass), entry.data[CONF_USERNAME], entry.data[CONF_PASSWORD])
    try:
        await api.login()
    except CherubiniAuthError as err:
        raise ConfigEntryAuthFailed(str(err)) from err
    except CherubiniError as err:
        raise ConfigEntryNotReady(str(err)) from err

    coordinator = CherubiniCoordinator(hass, entry, api)
    await coordinator.async_config_entry_first_refresh()
    entry.runtime_data = coordinator

    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    entry.async_on_unload(entry.add_update_listener(_async_reload))
    return True


async def _async_reload(hass: HomeAssistant, entry: CherubiniConfigEntry) -> None:
    await hass.config_entries.async_reload(entry.entry_id)


async def async_unload_entry(hass: HomeAssistant, entry: CherubiniConfigEntry) -> bool:
    """Unload a config entry."""
    entry.runtime_data.stop_fast_polling()
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
