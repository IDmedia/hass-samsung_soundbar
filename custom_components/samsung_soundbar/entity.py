"""Base entity of the Samsung Soundbar integration."""

from __future__ import annotations

from homeassistant.helpers.device_registry import (
    CONNECTION_NETWORK_MAC,
    DeviceInfo,
    format_mac,
)
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN, MANUFACTURER
from .coordinator import SoundbarConfigEntry, SoundbarCoordinator


def device_key(entry: SoundbarConfigEntry) -> str:
    """Return the id that the soundbar's device and entities are keyed on."""
    return entry.unique_id or entry.entry_id


class SoundbarEntity(CoordinatorEntity[SoundbarCoordinator]):
    """An entity that belongs to the soundbar's device."""

    _attr_has_entity_name = True

    def __init__(
        self, coordinator: SoundbarCoordinator, entry: SoundbarConfigEntry
    ) -> None:
        """Initialize the entity."""
        super().__init__(coordinator)
        info = coordinator.info
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, device_key(entry))},
            connections={(CONNECTION_NETWORK_MAC, format_mac(info.mac))}
            if info.mac
            else set(),
            manufacturer=MANUFACTURER,
            model=info.model,
            name=entry.title,
            sw_version=info.sw_version,
        )
