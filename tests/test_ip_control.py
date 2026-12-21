"""Tests for soundbars with the JSON-RPC IP control API (2024+ models)."""

from __future__ import annotations

from unittest.mock import patch

from homeassistant.components.media_player import (
    ATTR_INPUT_SOURCE,
    ATTR_MEDIA_VOLUME_LEVEL,
    ATTR_SOUND_MODE,
    DOMAIN as MP_DOMAIN,
    SERVICE_SELECT_SOUND_MODE,
)
from homeassistant.config_entries import SOURCE_USER
from homeassistant.const import ATTR_ENTITY_ID, SERVICE_VOLUME_SET, STATE_ON
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.helpers import entity_registry as er

from custom_components.samsung_soundbar.api import (
    IpControlError,
    SoundbarConnectionError,
)
from custom_components.samsung_soundbar.const import DOMAIN

ENTITY = "media_player.samsung_soundbar"


async def test_ip_control(hass: HomeAssistant) -> None:
    """A 2024+ soundbar is found on port 1516 and controlled over JSON-RPC."""
    device = {
        "power": "powerOn",
        "volume": 8,
        "mute": False,
        "inputSource": "E_ARC",
        "soundMode": "STANDARD",
    }
    calls: list[dict] = []
    tokens = iter(["t1", "t2"])

    async def _post(self, payload):
        calls.append(payload)
        method = payload["method"]
        if method == "createAccessToken":
            return {"AccessToken": next(tokens)}
        params = payload["params"]
        if params["AccessToken"] == "t1" and method == "getVolume":
            # The SmartThings app took the token away.
            raise IpControlError("stale", -32000)
        match method:
            case "powerControl":
                return {"power": device["power"]}
            case "getIdentifier":
                return {"identifier": "abc123"}
            case "getVolume":
                return {"volume": device["volume"]}
            case "getMute":
                return {"mute": device["mute"]}
            case "inputSelectControl":
                return {"inputSource": device["inputSource"]}
            case "soundModeControl":
                if "soundMode" in params:
                    device["soundMode"] = params["soundMode"]
                return {"soundMode": device["soundMode"]}
            case "volumeControl":
                device["volume"] = params["volume"]
                return {"success": True}
        return {}

    async def _no_wam(self, *args):
        raise SoundbarConnectionError("no WAM")

    with (
        patch("custom_components.samsung_soundbar.api.WamClient._request", _no_wam),
        patch("custom_components.samsung_soundbar.api.IpControlClient._post", _post),
    ):
        result = await hass.config_entries.flow.async_init(
            DOMAIN, context={"source": SOURCE_USER}
        )
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], {"host": "10.0.0.7"}
        )
        await hass.async_block_till_done()
        assert result["type"] is FlowResultType.CREATE_ENTRY
        assert result["data"]["protocol"] == "ip_control"
        assert result["data"]["port"] == 1516
        assert result["result"].unique_id == "abc123"

        state = hass.states.get(ENTITY)
        assert state.state == STATE_ON
        assert state.attributes[ATTR_INPUT_SOURCE] == "E_ARC"
        assert state.attributes[ATTR_SOUND_MODE] == "STANDARD"
        assert state.attributes[ATTR_MEDIA_VOLUME_LEVEL] == 0.2
        # Models with sound modes also get an opt-in sound mode sensor.
        sensor = er.async_get(hass).async_get("sensor.samsung_soundbar_sound_mode")
        assert sensor.disabled_by is er.RegistryEntryDisabler.INTEGRATION

        await hass.services.async_call(
            MP_DOMAIN,
            SERVICE_SELECT_SOUND_MODE,
            {ATTR_ENTITY_ID: ENTITY, ATTR_SOUND_MODE: "MOVIE"},
            blocking=True,
        )
        await hass.services.async_call(
            MP_DOMAIN,
            SERVICE_VOLUME_SET,
            {ATTR_ENTITY_ID: ENTITY, ATTR_MEDIA_VOLUME_LEVEL: 0.5},
            blocking=True,
        )
    assert device["soundMode"] == "MOVIE"
    assert device["volume"] == 20
