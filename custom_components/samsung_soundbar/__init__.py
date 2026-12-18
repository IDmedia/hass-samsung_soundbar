from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant

from .media_player import create_device

PLATFORMS = ["media_player", "sensor", "binary_sensor"]


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
  """Set up Samsung Soundbar from a config entry."""
  entry.runtime_data = create_device(hass, entry)
  await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
  return True


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
  """Unload a config entry."""
  return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
