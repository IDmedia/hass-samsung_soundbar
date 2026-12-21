"""Sensors of the Samsung Soundbar integration.

They repeat what the media player shows as attributes, for cards, history
and statistics that need an entity. They are disabled by default.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from homeassistant.components.sensor import (
    SensorEntity,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .api import SoundbarState
from .coordinator import SoundbarConfigEntry, SoundbarCoordinator
from .entity import SoundbarEntity, device_key


@dataclass(frozen=True, kw_only=True)
class SoundbarSensorDescription(SensorEntityDescription):
    """Describes a soundbar sensor."""

    value_fn: Callable[[SoundbarState], str | int | None]


VOLUME = SoundbarSensorDescription(
    key="volume",
    translation_key="volume",
    state_class=SensorStateClass.MEASUREMENT,
    entity_registry_enabled_default=False,
    value_fn=lambda state: state.volume,
)
SOURCE = SoundbarSensorDescription(
    key="source",
    translation_key="source",
    entity_registry_enabled_default=False,
    value_fn=lambda state: state.source,
)
SOUND_MODE = SoundbarSensorDescription(
    key="sound_mode",
    translation_key="sound_mode",
    entity_registry_enabled_default=False,
    value_fn=lambda state: state.sound_mode,
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: SoundbarConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up the sensors of a soundbar."""
    coordinator = entry.runtime_data
    descriptions = [VOLUME, SOURCE]
    if coordinator.client.supports_sound_mode:
        descriptions.append(SOUND_MODE)
    async_add_entities(
        SoundbarSensor(coordinator, entry, description) for description in descriptions
    )


class SoundbarSensor(SoundbarEntity, SensorEntity):
    """A value read from the soundbar."""

    entity_description: SoundbarSensorDescription

    def __init__(
        self,
        coordinator: SoundbarCoordinator,
        entry: SoundbarConfigEntry,
        description: SoundbarSensorDescription,
    ) -> None:
        """Initialize the sensor."""
        super().__init__(coordinator, entry)
        self.entity_description = description
        self._attr_unique_id = f"{device_key(entry)}_{description.key}"

    @property
    def native_value(self) -> str | int | None:
        """Return the value."""
        return self.entity_description.value_fn(self.coordinator.data)
