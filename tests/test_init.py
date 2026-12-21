"""Tests for the Samsung Soundbar integration."""

from __future__ import annotations

from homeassistant.components.media_player import (
    ATTR_INPUT_SOURCE,
    ATTR_MEDIA_TITLE,
    ATTR_MEDIA_VOLUME_LEVEL,
    ATTR_MEDIA_VOLUME_MUTED,
    DOMAIN as MP_DOMAIN,
    SERVICE_SELECT_SOURCE,
)
from homeassistant.config_entries import (
    SOURCE_RECONFIGURE,
    SOURCE_SSDP,
    SOURCE_USER,
    ConfigEntryState,
)
from homeassistant.const import (
    ATTR_ENTITY_ID,
    SERVICE_TURN_OFF,
    SERVICE_VOLUME_MUTE,
    SERVICE_VOLUME_SET,
    STATE_OFF,
    STATE_ON,
    STATE_UNAVAILABLE,
)
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers import entity_registry as er, issue_registry as ir
from homeassistant.helpers.service_info.ssdp import SsdpServiceInfo
from homeassistant.setup import async_setup_component
import pytest

from custom_components.samsung_soundbar.const import DOMAIN

ENTITY = "media_player.living_room"


async def _add_via_ui(hass: HomeAssistant, host: str = "10.0.0.5") -> dict:
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_USER}
    )
    assert result["type"] is FlowResultType.FORM
    return await hass.config_entries.flow.async_configure(
        result["flow_id"], {"host": host}
    )


async def test_user_flow_detects_port(hass: HomeAssistant, soundbar) -> None:
    """The port and protocol are found without the user entering them."""
    soundbar.ports = {55001}
    result = await _add_via_ui(hass)
    await hass.async_block_till_done()
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["title"] == "Living room"
    assert result["data"] == {"host": "10.0.0.5", "port": 55001, "protocol": "wam"}
    assert result["result"].unique_id == "aa:bb:cc:dd:ee:ff"

    state = hass.states.get(ENTITY)
    assert state.state == STATE_ON
    assert state.attributes[ATTR_INPUT_SOURCE] == "hdmi1"
    assert state.attributes[ATTR_MEDIA_VOLUME_LEVEL] == 0.25


async def test_user_flow_cannot_connect(hass: HomeAssistant, soundbar) -> None:
    """An unreachable soundbar shows an error."""
    soundbar.online = False
    result = await _add_via_ui(hass)
    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == {"base": "cannot_connect"}


async def test_duplicate_updates_host(hass: HomeAssistant, soundbar) -> None:
    """Adding the same soundbar again updates its address."""
    await _add_via_ui(hass, "10.0.0.5")
    result = await _add_via_ui(hass, "10.0.0.6")
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "already_configured"
    assert hass.config_entries.async_entries(DOMAIN)[0].data["host"] == "10.0.0.6"


async def test_ssdp(hass: HomeAssistant, soundbar) -> None:
    """A discovered soundbar is offered for setup."""
    result = await hass.config_entries.flow.async_init(
        DOMAIN,
        context={"source": SOURCE_SSDP},
        data=SsdpServiceInfo(
            ssdp_usn="uuid:x",
            ssdp_st="urn:schemas-upnp-org:device:MediaRenderer:1",
            ssdp_location="http://10.0.0.5:7676/dmr",
            upnp={},
        ),
    )
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "confirm"
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {})
    assert result["type"] is FlowResultType.CREATE_ENTRY


async def test_yaml_import_keeps_entity(hass: HomeAssistant, soundbar) -> None:
    """A YAML setup is imported and keeps its entity and settings."""
    entity_registry = er.async_get(hass)
    old = entity_registry.async_get_or_create(
        MP_DOMAIN, DOMAIN, "my-soundbar", suggested_object_id="soundbar"
    )
    assert await async_setup_component(
        hass,
        MP_DOMAIN,
        {
            MP_DOMAIN: {
                "platform": DOMAIN,
                "name": "Soundbar",
                "host": "10.0.0.5",
                "port": "56001",
                "max_volume": "20",
                "unique_id": "my-soundbar",
            }
        },
    )
    await hass.async_block_till_done()

    entry = hass.config_entries.async_entries(DOMAIN)[0]
    assert entry.title == "Soundbar"
    assert entry.options["max_volume"] == 20
    assert entity_registry.async_get(old.entity_id).config_entry_id == entry.entry_id
    assert (
        hass.states.get("media_player.soundbar").attributes[ATTR_MEDIA_VOLUME_LEVEL]
        == 0.5
    )
    assert ir.async_get(hass).async_get_issue(
        "homeassistant", f"deprecated_yaml_{DOMAIN}"
    )


async def test_commands(hass: HomeAssistant, soundbar) -> None:
    """Commands reach the soundbar and update the state."""
    await _add_via_ui(hass)
    await hass.async_block_till_done()

    await hass.services.async_call(
        MP_DOMAIN,
        SERVICE_VOLUME_SET,
        {ATTR_ENTITY_ID: ENTITY, ATTR_MEDIA_VOLUME_LEVEL: 0.5},
        blocking=True,
    )
    assert soundbar.volume == 20
    await hass.services.async_call(
        MP_DOMAIN,
        SERVICE_VOLUME_MUTE,
        {ATTR_ENTITY_ID: ENTITY, ATTR_MEDIA_VOLUME_MUTED: True},
        blocking=True,
    )
    assert soundbar.mute == "on"
    assert hass.states.get(ENTITY).attributes[ATTR_MEDIA_VOLUME_MUTED] is True
    await hass.services.async_call(
        MP_DOMAIN,
        SERVICE_SELECT_SOURCE,
        {ATTR_ENTITY_ID: ENTITY, ATTR_INPUT_SOURCE: "optical"},
        blocking=True,
    )
    assert soundbar.function == "optical"
    with pytest.raises(ServiceValidationError):
        await hass.services.async_call(
            MP_DOMAIN,
            SERVICE_SELECT_SOURCE,
            {ATTR_ENTITY_ID: ENTITY, ATTR_INPUT_SOURCE: "nope"},
            blocking=True,
        )
    await hass.services.async_call(
        MP_DOMAIN, SERVICE_TURN_OFF, {ATTR_ENTITY_ID: ENTITY}, blocking=True
    )
    assert hass.states.get(ENTITY).state == STATE_OFF


async def test_tunein_title(hass: HomeAssistant, soundbar) -> None:
    """Radio from Wi-Fi shows its title."""
    soundbar.function, soundbar.submode = "wifi", "cp"
    await _add_via_ui(hass)
    await hass.async_block_till_done()
    assert hass.states.get(ENTITY).attributes[ATTR_MEDIA_TITLE] == "NRK P3"


async def test_options_and_unavailable(hass: HomeAssistant, soundbar) -> None:
    """Options reload the entry; an unreachable soundbar is unavailable."""
    result = await _add_via_ui(hass)
    entry = result["result"]
    await hass.async_block_till_done()

    result = await hass.config_entries.options.async_init(entry.entry_id)
    result = await hass.config_entries.options.async_configure(
        result["flow_id"],
        {"max_volume": 100, "power_options": False, "sources": ["hdmi1", "soundshare"]},
    )
    await hass.async_block_till_done()
    assert entry.state is ConfigEntryState.LOADED
    state = hass.states.get(ENTITY)
    assert state.attributes["source_list"] == ["hdmi1", "soundshare"]
    assert state.attributes[ATTR_MEDIA_VOLUME_LEVEL] == 0.1

    soundbar.online = False
    await entry.runtime_data.async_refresh()
    await hass.async_block_till_done()
    assert hass.states.get(ENTITY).state == STATE_UNAVAILABLE


async def test_unload(hass: HomeAssistant, soundbar) -> None:
    """The entry unloads."""
    entry = (await _add_via_ui(hass))["result"]
    await hass.async_block_till_done()
    assert await hass.config_entries.async_unload(entry.entry_id)
    assert entry.state is ConfigEntryState.NOT_LOADED


async def test_reconfigure(hass: HomeAssistant, soundbar) -> None:
    """The host can be changed."""
    entry = (await _add_via_ui(hass))["result"]
    await hass.async_block_till_done()
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_RECONFIGURE, "entry_id": entry.entry_id}
    )
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"host": "10.0.0.9"}
    )
    assert result["reason"] == "reconfigure_successful"
    assert entry.data["host"] == "10.0.0.9"
