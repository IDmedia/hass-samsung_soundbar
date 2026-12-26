"""Tests for several soundbars in one Home Assistant."""

from __future__ import annotations

from unittest.mock import patch

from homeassistant.components.media_player import (
    ATTR_INPUT_SOURCE,
    ATTR_MEDIA_VOLUME_MUTED,
    DOMAIN as MP_DOMAIN,
)
from homeassistant.config_entries import SOURCE_USER, ConfigEntryState
from homeassistant.const import ATTR_ENTITY_ID, SERVICE_VOLUME_MUTE, STATE_UNAVAILABLE
from homeassistant.core import HomeAssistant
from homeassistant.helpers import device_registry as dr, entity_registry as er

from custom_components.samsung_soundbar.api import SoundbarConnectionError
from custom_components.samsung_soundbar.const import DOMAIN

from .conftest import FakeWamSoundbar


class FakeSoundbar(FakeWamSoundbar):
    """A WAM soundbar with its own MAC address."""

    def __init__(self, mac: str) -> None:
        super().__init__()
        self.mac = mac

    async def request(self, client, endpoint: str, command: str, timeout: float) -> str:
        answer = await super().request(client, endpoint, command, timeout)
        return answer.replace("AA:BB:CC:DD:EE:FF", self.mac)


async def _add(hass: HomeAssistant, host: str) -> dict:
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_USER}
    )
    return await hass.config_entries.flow.async_configure(
        result["flow_id"], {"host": host}
    )


async def test_two_soundbars(hass: HomeAssistant) -> None:
    """Two soundbars, even with the same name, stay apart."""
    bars = {
        "10.0.0.5": FakeSoundbar("AA:BB:CC:00:00:01"),
        "10.0.0.6": FakeSoundbar("AA:BB:CC:00:00:02"),
    }
    bars["10.0.0.6"].function = "optical"

    async def _request(self, endpoint, command, timeout, attempts=1):
        return await bars[self.host].request(self, endpoint, command, timeout)

    with (
        patch("custom_components.samsung_soundbar.api.WamClient._request", _request),
        patch(
            "custom_components.samsung_soundbar.api.IpControlClient._post",
            side_effect=SoundbarConnectionError("no"),
        ),
    ):
        first = await _add(hass, "10.0.0.5")
        second = await _add(hass, "10.0.0.6")
        await hass.async_block_till_done()

        # Both are named "Living room" by the soundbar.
        assert first["title"] == second["title"] == "Living room"
        assert first["result"].unique_id == "aa:bb:cc:00:00:01"
        assert second["result"].unique_id == "aa:bb:cc:00:00:02"
        assert len(dr.async_get(hass).devices) == 2

        one = hass.states.get("media_player.living_room")
        two = hass.states.get("media_player.living_room_2")
        assert one.attributes[ATTR_INPUT_SOURCE] == "hdmi1"
        assert two.attributes[ATTR_INPUT_SOURCE] == "optical"

        ent_reg = er.async_get(hass)
        assert (
            len(er.async_entries_for_config_entry(ent_reg, first["result"].entry_id))
            == 4
        )
        assert (
            len(er.async_entries_for_config_entry(ent_reg, second["result"].entry_id))
            == 4
        )
        assert (
            ent_reg.async_get("sensor.living_room_volume").device_id
            != ent_reg.async_get("sensor.living_room_volume_2").device_id
        )

        # A command goes to the right soundbar only.
        await hass.services.async_call(
            MP_DOMAIN,
            SERVICE_VOLUME_MUTE,
            {
                ATTR_ENTITY_ID: "media_player.living_room_2",
                ATTR_MEDIA_VOLUME_MUTED: True,
            },
            blocking=True,
        )
        assert bars["10.0.0.5"].mute == "off"
        assert bars["10.0.0.6"].mute == "on"

        # One soundbar going away doesn't affect the other.
        bars["10.0.0.5"].online = False
        await first["result"].runtime_data.async_refresh()
        await hass.async_block_till_done()
        assert hass.states.get("media_player.living_room").state == STATE_UNAVAILABLE
        assert hass.states.get("media_player.living_room_2").state != STATE_UNAVAILABLE

        # Removing one leaves the other running.
        await hass.config_entries.async_remove(first["result"].entry_id)
        await hass.async_block_till_done()
        assert second["result"].state is ConfigEntryState.LOADED
        assert hass.states.get("media_player.living_room_2").state != STATE_UNAVAILABLE
