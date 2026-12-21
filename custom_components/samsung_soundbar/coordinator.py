"""Data update coordinator for the Samsung Soundbar integration."""

from __future__ import annotations

import logging

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .api import SoundbarClient, SoundbarError, SoundbarInfo, SoundbarState
from .const import DOMAIN, SCAN_INTERVAL

_LOGGER = logging.getLogger(__name__)

type SoundbarConfigEntry = ConfigEntry[SoundbarCoordinator]


class SoundbarCoordinator(DataUpdateCoordinator[SoundbarState]):
    """Polls the state of one soundbar."""

    config_entry: SoundbarConfigEntry

    def __init__(
        self,
        hass: HomeAssistant,
        entry: SoundbarConfigEntry,
        client: SoundbarClient,
        info: SoundbarInfo,
        power_options: bool,
    ) -> None:
        """Initialize the coordinator."""
        super().__init__(
            hass,
            _LOGGER,
            config_entry=entry,
            name=f"{DOMAIN} {client.host}",
            update_interval=SCAN_INTERVAL,
        )
        self.client = client
        self.info = info
        self.power_options = power_options

    async def _async_update_data(self) -> SoundbarState:
        try:
            return await self.client.async_get_state(self.power_options)
        except SoundbarError as err:
            raise UpdateFailed(str(err)) from err
