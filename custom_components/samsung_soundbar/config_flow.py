"""Config flow for the Samsung Soundbar integration."""

from __future__ import annotations

import logging
import re
from typing import Any
from urllib.parse import urlparse

from homeassistant.config_entries import (
    ConfigEntry,
    ConfigFlow,
    ConfigFlowResult,
    OptionsFlow,
)
from homeassistant.const import CONF_HOST, CONF_NAME, CONF_PORT, CONF_UNIQUE_ID
from homeassistant.core import callback
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.device_registry import format_mac
from homeassistant.helpers.selector import (
    BooleanSelector,
    NumberSelector,
    NumberSelectorConfig,
    NumberSelectorMode,
    SelectSelector,
    SelectSelectorConfig,
    TextSelector,
)
from homeassistant.helpers.service_info.ssdp import SsdpServiceInfo
import voluptuous as vol

from .api import (
    SoundbarClient,
    SoundbarConnectionError,
    SoundbarInfo,
    WamClient,
    async_detect,
    detection_candidates,
)
from .const import (
    CONF_MAX_VOLUME,
    CONF_POWER_OPTIONS,
    CONF_PROTOCOL,
    CONF_SOURCES,
    DEFAULT_MAX_VOLUME,
    DEFAULT_NAME,
    DEFAULT_POWER_OPTIONS,
    DOMAIN,
    IP_CONTROL_SOURCES,
    PROTOCOL_IP_CONTROL,
    PROTOCOL_WAM,
    WAM_DEFAULT_SOURCES,
    WAM_KNOWN_SOURCES,
    WAM_PORTS,
)

_LOGGER = logging.getLogger(__name__)

_MAC_RE = re.compile(r"^([0-9a-f]{2}:){5}[0-9a-f]{2}$")


def _connection_schema(defaults: dict[str, Any]) -> vol.Schema:
    port = defaults.get(CONF_PORT)
    return vol.Schema(
        {
            vol.Required(
                CONF_HOST, default=defaults.get(CONF_HOST, vol.UNDEFINED)
            ): TextSelector(),
            vol.Optional(
                CONF_PORT,
                description={"suggested_value": port} if port else None,
            ): vol.All(vol.Coerce(int), vol.Range(min=1, max=65535)),
        }
    )


def _unique_id(client: SoundbarClient, info: SoundbarInfo) -> str:
    """Return the most stable id available for a soundbar."""
    if info.mac:
        return format_mac(info.mac)
    if info.identifier:
        return str(info.identifier)
    return f"{client.host}:{client.port}"


def _entry_data(client: SoundbarClient) -> dict[str, Any]:
    return {
        CONF_HOST: client.host,
        CONF_PORT: client.port,
        CONF_PROTOCOL: client.protocol,
    }


class SamsungSoundbarConfigFlow(ConfigFlow, domain=DOMAIN):
    """Handle a config flow for Samsung Soundbar."""

    VERSION = 1

    def __init__(self) -> None:
        """Initialize the flow."""
        self._client: SoundbarClient | None = None
        self._info: SoundbarInfo | None = None

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> SamsungSoundbarOptionsFlow:
        """Return the options flow."""
        return SamsungSoundbarOptionsFlow()

    async def _async_detect(
        self, host: str, port: int | None
    ) -> tuple[SoundbarClient, SoundbarInfo]:
        return await async_detect(
            host, async_get_clientsession(self.hass), detection_candidates(port)
        )

    def _create_entry(
        self,
        client: SoundbarClient,
        info: SoundbarInfo,
        extra_data: dict[str, Any] | None = None,
        options: dict[str, Any] | None = None,
    ) -> ConfigFlowResult:
        title = (extra_data or {}).get(CONF_NAME) or info.name or DEFAULT_NAME
        return self.async_create_entry(
            title=title,
            data={**_entry_data(client), **(extra_data or {})},
            options=options
            or {
                CONF_MAX_VOLUME: DEFAULT_MAX_VOLUME,
                CONF_POWER_OPTIONS: DEFAULT_POWER_OPTIONS,
                CONF_SOURCES: list(client.default_sources),
            },
        )

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Handle a soundbar added by the user."""
        errors: dict[str, str] = {}
        if user_input is not None:
            host = user_input[CONF_HOST].strip()
            try:
                client, info = await self._async_detect(host, user_input.get(CONF_PORT))
            except SoundbarConnectionError:
                errors["base"] = "cannot_connect"
            except Exception:
                _LOGGER.exception("Unexpected error while connecting to %s", host)
                errors["base"] = "unknown"
            else:
                await self.async_set_unique_id(_unique_id(client, info))
                self._abort_if_unique_id_configured(updates=_entry_data(client))
                return self._create_entry(client, info)

        return self.async_show_form(
            step_id="user",
            data_schema=_connection_schema(user_input or {}),
            errors=errors,
        )

    async def async_step_ssdp(
        self, discovery_info: SsdpServiceInfo
    ) -> ConfigFlowResult:
        """Handle a soundbar found with SSDP."""
        host = urlparse(discovery_info.ssdp_location or "").hostname
        if not host:
            return self.async_abort(reason="not_samsung_soundbar")
        self._async_abort_entries_match({CONF_HOST: host})
        try:
            client, info = await async_detect(
                host,
                async_get_clientsession(self.hass),
                [(PROTOCOL_WAM, port) for port in WAM_PORTS],
            )
        except SoundbarConnectionError:
            return self.async_abort(reason="not_samsung_soundbar")

        await self.async_set_unique_id(_unique_id(client, info))
        self._abort_if_unique_id_configured(updates=_entry_data(client))

        self._client, self._info = client, info
        self.context["title_placeholders"] = {"name": info.name or DEFAULT_NAME}
        return await self.async_step_confirm()

    async def async_step_confirm(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Confirm adding a discovered soundbar."""
        assert self._client is not None and self._info is not None
        if user_input is not None:
            return self._create_entry(self._client, self._info)

        self._set_confirm_only()
        return self.async_show_form(
            step_id="confirm",
            description_placeholders={
                "name": self._info.name or DEFAULT_NAME,
                "model": self._info.model or "-",
                "host": self._client.host,
            },
        )

    async def async_step_import(self, import_data: dict[str, Any]) -> ConfigFlowResult:
        """Import a soundbar from configuration.yaml."""
        host: str = import_data[CONF_HOST]
        port = int(import_data.get(CONF_PORT, WAM_PORTS[0]))
        self._async_abort_entries_match({CONF_HOST: host})

        extra_data = {CONF_NAME: import_data.get(CONF_NAME, DEFAULT_NAME)}
        if legacy_unique_id := import_data.get(CONF_UNIQUE_ID):
            # Keeps the entity (and its history) of the YAML setup.
            extra_data[CONF_UNIQUE_ID] = legacy_unique_id

        options = {
            CONF_MAX_VOLUME: int(import_data.get(CONF_MAX_VOLUME, DEFAULT_MAX_VOLUME)),
            CONF_POWER_OPTIONS: import_data.get(
                CONF_POWER_OPTIONS, DEFAULT_POWER_OPTIONS
            ),
            CONF_SOURCES: list(WAM_DEFAULT_SOURCES),
        }

        try:
            client, info = await self._async_detect(host, port)
        except SoundbarConnectionError:
            # The soundbar may simply be unplugged right now. Import anyway, so
            # the user does not lose the entity; setup retries until it answers.
            client = WamClient(host, port, async_get_clientsession(self.hass))
            info = SoundbarInfo()

        await self.async_set_unique_id(_unique_id(client, info))
        self._abort_if_unique_id_configured()
        return self._create_entry(client, info, extra_data, options)

    async def async_step_reconfigure(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Change the host or port of a soundbar."""
        entry = self._get_reconfigure_entry()
        errors: dict[str, str] = {}
        if user_input is not None:
            host = user_input[CONF_HOST].strip()
            try:
                client, info = await self._async_detect(host, user_input.get(CONF_PORT))
            except SoundbarConnectionError:
                errors["base"] = "cannot_connect"
            except Exception:
                _LOGGER.exception("Unexpected error while connecting to %s", host)
                errors["base"] = "unknown"
            else:
                new_unique_id = _unique_id(client, info)
                if (
                    entry.unique_id
                    and _MAC_RE.match(entry.unique_id)
                    and _MAC_RE.match(new_unique_id)
                    and entry.unique_id != new_unique_id
                ):
                    return self.async_abort(reason="wrong_device")
                return self.async_update_reload_and_abort(
                    entry, data_updates=_entry_data(client)
                )

        return self.async_show_form(
            step_id="reconfigure",
            data_schema=_connection_schema(user_input or dict(entry.data)),
            errors=errors,
        )


class SamsungSoundbarOptionsFlow(OptionsFlow):
    """Options of a soundbar."""

    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Manage the options."""
        if user_input is not None:
            return self.async_create_entry(data=user_input)

        entry = self.config_entry
        is_ip_control = entry.data.get(CONF_PROTOCOL) == PROTOCOL_IP_CONTROL
        default_sources = IP_CONTROL_SOURCES if is_ip_control else WAM_DEFAULT_SOURCES
        known_sources = IP_CONTROL_SOURCES if is_ip_control else WAM_KNOWN_SOURCES

        def current(key: str, default: Any) -> Any:
            return entry.options.get(key, entry.data.get(key, default))

        sources = current(CONF_SOURCES, list(default_sources))
        schema = vol.Schema(
            {
                vol.Required(
                    CONF_MAX_VOLUME,
                    default=int(current(CONF_MAX_VOLUME, DEFAULT_MAX_VOLUME)),
                ): NumberSelector(
                    NumberSelectorConfig(
                        min=1, max=100, step=1, mode=NumberSelectorMode.SLIDER
                    )
                ),
                vol.Required(
                    CONF_POWER_OPTIONS,
                    default=bool(current(CONF_POWER_OPTIONS, DEFAULT_POWER_OPTIONS)),
                ): BooleanSelector(),
                vol.Required(CONF_SOURCES, default=sources): SelectSelector(
                    SelectSelectorConfig(
                        options=sorted(set(known_sources) | set(sources)),
                        multiple=True,
                        custom_value=True,
                    )
                ),
            }
        )
        return self.async_show_form(step_id="init", data_schema=schema)
