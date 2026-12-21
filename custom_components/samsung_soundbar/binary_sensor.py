"""Binary sensor of the Samsung Soundbar integration.

It repeats the mute state of the media player, for cards and history that
need an entity. It is disabled by default.
"""

from __future__ import annotations

from homeassistant.components.binary_sensor import BinarySensorEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .coordinator import SoundbarConfigEntry, SoundbarCoordinator
from .entity import SoundbarEntity, device_key


async def async_setup_entry(
    hass: HomeAssistant,
    entry: SoundbarConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up the binary sensor of a soundbar."""
    async_add_entities([SoundbarMutedSensor(entry.runtime_data, entry)])


class SoundbarMutedSensor(SoundbarEntity, BinarySensorEntity):
    """On while the soundbar is muted."""

    _attr_translation_key = "muted"
    _attr_entity_registry_enabled_default = False

    def __init__(
        self, coordinator: SoundbarCoordinator, entry: SoundbarConfigEntry
    ) -> None:
        """Initialize the binary sensor."""
        super().__init__(coordinator, entry)
        self._attr_unique_id = f"{device_key(entry)}_muted"

    @property
    def is_on(self) -> bool | None:
        """Return True if the soundbar is muted."""
        return self.coordinator.data.muted
