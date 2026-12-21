"""The Samsung Soundbar integration."""

from __future__ import annotations

from homeassistant.const import CONF_HOST, CONF_PORT, Platform
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryNotReady
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .api import SoundbarError, create_client
from .const import (
    CONF_POWER_OPTIONS,
    CONF_PROTOCOL,
    DEFAULT_POWER_OPTIONS,
    PROTOCOL_WAM,
    WAM_PORTS,
)
from .coordinator import SoundbarConfigEntry, SoundbarCoordinator

PLATFORMS = [Platform.BINARY_SENSOR, Platform.MEDIA_PLAYER, Platform.SENSOR]


def get_setting(entry: SoundbarConfigEntry, key: str, default):
    """Return a setting from the options, falling back to the entry data."""
    return entry.options.get(key, entry.data.get(key, default))


async def async_setup_entry(hass: HomeAssistant, entry: SoundbarConfigEntry) -> bool:
    """Set up a soundbar from a config entry."""
    client = create_client(
        entry.data.get(CONF_PROTOCOL, PROTOCOL_WAM),
        entry.data[CONF_HOST],
        int(entry.data.get(CONF_PORT, WAM_PORTS[0])),
        async_get_clientsession(hass),
    )
    try:
        info = await client.async_get_info()
    except SoundbarError as err:
        raise ConfigEntryNotReady(
            f"Unable to reach the soundbar at {client.host}:{client.port}"
        ) from err

    coordinator = SoundbarCoordinator(
        hass,
        entry,
        client,
        info,
        get_setting(entry, CONF_POWER_OPTIONS, DEFAULT_POWER_OPTIONS),
    )
    await coordinator.async_config_entry_first_refresh()
    entry.runtime_data = coordinator

    entry.async_on_unload(entry.add_update_listener(_async_update_listener))
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


async def async_unload_entry(hass: HomeAssistant, entry: SoundbarConfigEntry) -> bool:
    """Unload a config entry."""
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)


async def _async_update_listener(
    hass: HomeAssistant, entry: SoundbarConfigEntry
) -> None:
    """Reload the entry when its options change."""
    await hass.config_entries.async_reload(entry.entry_id)
