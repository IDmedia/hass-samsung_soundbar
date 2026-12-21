"""Media player entity of the Samsung Soundbar integration."""

from __future__ import annotations

from collections.abc import Awaitable
import dataclasses
import logging
from typing import Any

from homeassistant.components import media_source
from homeassistant.components.media_player import (
    PLATFORM_SCHEMA as MEDIA_PLAYER_PLATFORM_SCHEMA,
    BrowseMedia,
    MediaPlayerDeviceClass,
    MediaPlayerEntity,
    MediaPlayerEntityFeature,
    MediaPlayerState,
    MediaType,
    async_process_play_media_url,
)
from homeassistant.config_entries import SOURCE_IMPORT
from homeassistant.const import CONF_HOST, CONF_NAME, CONF_PORT, CONF_UNIQUE_ID
from homeassistant.core import DOMAIN as HOMEASSISTANT_DOMAIN, HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
from homeassistant.helpers import config_validation as cv, issue_registry as ir
from homeassistant.helpers.device_registry import (
    CONNECTION_NETWORK_MAC,
    DeviceInfo,
    format_mac,
)
from homeassistant.helpers.entity_platform import (
    AddConfigEntryEntitiesCallback,
    AddEntitiesCallback,
)
from homeassistant.helpers.typing import ConfigType, DiscoveryInfoType
from homeassistant.helpers.update_coordinator import CoordinatorEntity
import voluptuous as vol

from . import get_setting
from .api import SoundbarError
from .const import (
    CONF_MAX_VOLUME,
    CONF_POWER_OPTIONS,
    CONF_SOURCES,
    DEFAULT_MAX_VOLUME,
    DEFAULT_NAME,
    DEFAULT_POWER_OPTIONS,
    DOMAIN,
    MANUFACTURER,
    WAM_PORTS,
)
from .coordinator import SoundbarConfigEntry, SoundbarCoordinator

_LOGGER = logging.getLogger(__name__)

# Only used to import a YAML setup into a config entry.
PLATFORM_SCHEMA = MEDIA_PLAYER_PLATFORM_SCHEMA.extend(
    {
        vol.Required(CONF_HOST, default="127.0.0.1"): cv.string,
        vol.Optional(CONF_UNIQUE_ID): cv.string,
        vol.Optional(CONF_NAME, default=DEFAULT_NAME): cv.string,
        vol.Optional(CONF_PORT, default=WAM_PORTS[0]): cv.port,
        vol.Optional(CONF_MAX_VOLUME, default=DEFAULT_MAX_VOLUME): vol.All(
            vol.Coerce(int), vol.Range(min=1, max=100)
        ),
        vol.Optional(CONF_POWER_OPTIONS, default=DEFAULT_POWER_OPTIONS): cv.boolean,
    }
)

BASE_FEATURES = (
    MediaPlayerEntityFeature.VOLUME_SET
    | MediaPlayerEntityFeature.VOLUME_STEP
    | MediaPlayerEntityFeature.VOLUME_MUTE
    | MediaPlayerEntityFeature.SELECT_SOURCE
)


async def async_setup_platform(
    hass: HomeAssistant,
    config: ConfigType,
    async_add_entities: AddEntitiesCallback,
    discovery_info: DiscoveryInfoType | None = None,
) -> None:
    """Import a YAML setup into a config entry."""
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_IMPORT}, data=dict(config)
    )
    if (
        result["type"] is FlowResultType.CREATE_ENTRY
        or result.get("reason") == "already_configured"
    ):
        ir.async_create_issue(
            hass,
            HOMEASSISTANT_DOMAIN,
            f"deprecated_yaml_{DOMAIN}",
            is_fixable=False,
            issue_domain=DOMAIN,
            severity=ir.IssueSeverity.WARNING,
            translation_key="deprecated_yaml",
            translation_placeholders={
                "domain": DOMAIN,
                "integration_title": "Samsung Soundbar",
            },
        )
    else:
        _LOGGER.warning("Could not import the YAML setup of %s: %s", DOMAIN, result)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: SoundbarConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up the media player of a soundbar."""
    async_add_entities([SoundbarMediaPlayer(entry.runtime_data, entry)])


class SoundbarMediaPlayer(CoordinatorEntity[SoundbarCoordinator], MediaPlayerEntity):
    """A Samsung soundbar."""

    _attr_has_entity_name = True
    _attr_name = None
    _attr_device_class = MediaPlayerDeviceClass.SPEAKER
    _attr_media_content_type = MediaType.MUSIC

    def __init__(
        self, coordinator: SoundbarCoordinator, entry: SoundbarConfigEntry
    ) -> None:
        """Initialize the entity."""
        super().__init__(coordinator)
        client = coordinator.client
        info = coordinator.info
        self._client = client
        self._max_volume = int(get_setting(entry, CONF_MAX_VOLUME, DEFAULT_MAX_VOLUME))
        self._sources: list[str] = list(
            get_setting(entry, CONF_SOURCES, client.default_sources)
        )

        device_id = entry.unique_id or entry.entry_id
        # A unique_id from the old YAML setup keeps the entity of that setup.
        self._attr_unique_id = entry.data.get(CONF_UNIQUE_ID) or device_id
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, device_id)},
            connections={(CONNECTION_NETWORK_MAC, format_mac(info.mac))}
            if info.mac
            else set(),
            manufacturer=MANUFACTURER,
            model=info.model,
            name=entry.title,
            sw_version=info.sw_version,
        )

        features = BASE_FEATURES
        if coordinator.power_options:
            features |= (
                MediaPlayerEntityFeature.TURN_ON | MediaPlayerEntityFeature.TURN_OFF
            )
        if client.supports_sound_mode:
            features |= MediaPlayerEntityFeature.SELECT_SOUND_MODE
            self._attr_sound_mode_list = list(client.sound_modes)
        if client.supports_play_media:
            features |= (
                MediaPlayerEntityFeature.PLAY_MEDIA
                | MediaPlayerEntityFeature.BROWSE_MEDIA
            )
        self._attr_supported_features = features

    @property
    def state(self) -> MediaPlayerState:
        """Return the state of the soundbar."""
        return (
            MediaPlayerState.ON if self.coordinator.data.power else MediaPlayerState.OFF
        )

    @property
    def volume_level(self) -> float | None:
        """Return the volume, 0..1, where 1 is the configured max volume."""
        volume = self.coordinator.data.volume
        if volume is None:
            return None
        return max(0.0, min(1.0, volume / self._max_volume))

    @property
    def is_volume_muted(self) -> bool | None:
        """Return True if the soundbar is muted."""
        return self.coordinator.data.muted

    @property
    def source(self) -> str | None:
        """Return the current input."""
        return self.coordinator.data.source

    @property
    def source_list(self) -> list[str]:
        """Return the inputs the user can pick."""
        sources = sorted(self._sources)
        current = self.coordinator.data.source
        if current and current not in sources:
            sources.append(current)
        return sources

    @property
    def sound_mode(self) -> str | None:
        """Return the current sound mode."""
        return self.coordinator.data.sound_mode

    @property
    def media_title(self) -> str | None:
        """Return the title of what is playing."""
        return self.coordinator.data.media_title

    @property
    def media_artist(self) -> str | None:
        """Return the artist of what is playing."""
        return self.coordinator.data.media_artist

    @property
    def media_image_url(self) -> str | None:
        """Return the image of what is playing."""
        return self.coordinator.data.media_image_url

    async def _run(self, command: Awaitable[Any]) -> None:
        try:
            await command
        except SoundbarError as err:
            raise HomeAssistantError(f"Command to the soundbar failed: {err}") from err

    def _set_optimistic(self, **changes: Any) -> None:
        self.coordinator.async_set_updated_data(
            dataclasses.replace(self.coordinator.data, **changes)
        )

    async def async_turn_on(self) -> None:
        """Turn the soundbar on."""
        await self._run(self._client.async_set_power(True))
        await self.coordinator.async_request_refresh()

    async def async_turn_off(self) -> None:
        """Turn the soundbar off."""
        await self._run(self._client.async_set_power(False))
        await self.coordinator.async_request_refresh()

    async def async_set_volume_level(self, volume: float) -> None:
        """Set the volume, 0..1, where 1 is the configured max volume."""
        raw = round(volume * self._max_volume)
        await self._run(self._client.async_set_volume(raw))
        self._set_optimistic(volume=raw)

    async def async_mute_volume(self, mute: bool) -> None:
        """Mute or unmute."""
        await self._run(self._client.async_set_mute(mute))
        self._set_optimistic(muted=mute)

    async def async_select_source(self, source: str) -> None:
        """Switch the input."""
        if source not in self.source_list:
            raise ServiceValidationError(
                translation_domain=DOMAIN,
                translation_key="invalid_source",
                translation_placeholders={"source": source},
            )
        await self._run(self._client.async_select_source(source))
        self._set_optimistic(source=source)

    async def async_select_sound_mode(self, sound_mode: str) -> None:
        """Switch the sound mode."""
        await self._run(self._client.async_select_sound_mode(sound_mode))
        self._set_optimistic(sound_mode=sound_mode)

    async def async_play_media(
        self, media_type: MediaType | str, media_id: str, **kwargs: Any
    ) -> None:
        """Play an audio URL or media source item."""
        if media_source.is_media_source_id(media_id):
            item = await media_source.async_resolve_media(
                self.hass, media_id, self.entity_id
            )
            media_id = item.url
        media_id = async_process_play_media_url(self.hass, media_id)
        await self._run(self._client.async_play_url(media_id))

    async def async_browse_media(
        self,
        media_content_type: MediaType | str | None = None,
        media_content_id: str | None = None,
    ) -> BrowseMedia:
        """Browse the audio of the media sources."""
        return await media_source.async_browse_media(
            self.hass,
            media_content_id,
            content_filter=lambda item: item.media_content_type.startswith("audio/"),
        )
