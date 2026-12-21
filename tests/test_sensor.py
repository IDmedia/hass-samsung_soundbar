"""Tests for the opt-in sensors of the Samsung Soundbar integration."""

from __future__ import annotations

from datetime import timedelta

from homeassistant.config_entries import SOURCE_USER
from homeassistant.const import STATE_OFF, STATE_ON
from homeassistant.core import HomeAssistant
from homeassistant.helpers import device_registry as dr, entity_registry as er
from homeassistant.util import dt as dt_util
from pytest_homeassistant_custom_component.common import async_fire_time_changed

from custom_components.samsung_soundbar.const import DOMAIN

SENSORS = {
    "sensor.living_room_volume": "aa:bb:cc:dd:ee:ff_volume",
    "sensor.living_room_source": "aa:bb:cc:dd:ee:ff_source",
    "binary_sensor.living_room_muted": "aa:bb:cc:dd:ee:ff_muted",
}


async def _add(hass: HomeAssistant) -> str:
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_USER}
    )
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"host": "10.0.0.5"}
    )
    await hass.async_block_till_done()
    return result["result"].entry_id


async def test_sensors_disabled_by_default(hass: HomeAssistant, soundbar) -> None:
    """The sensors exist on the soundbar's device but are disabled."""
    await _add(hass)
    ent_reg = er.async_get(hass)
    player = ent_reg.async_get("media_player.living_room")
    for entity_id, unique_id in SENSORS.items():
        entry = ent_reg.async_get(entity_id)
        assert entry.unique_id == unique_id
        assert entry.disabled_by is er.RegistryEntryDisabler.INTEGRATION
        assert entry.device_id == player.device_id
        assert hass.states.get(entity_id) is None
    # The WAM API has no sound modes.
    assert ent_reg.async_get("sensor.living_room_sound_mode") is None
    assert len(dr.async_get(hass).devices) == 1


async def test_enabled_sensors_follow_soundbar(hass: HomeAssistant, soundbar) -> None:
    """Enabled sensors show the soundbar's values and follow changes."""
    entry_id = await _add(hass)
    ent_reg = er.async_get(hass)
    for entity_id in SENSORS:
        ent_reg.async_update_entity(entity_id, disabled_by=None)
    await hass.config_entries.async_reload(entry_id)
    await hass.async_block_till_done()

    assert hass.states.get("sensor.living_room_volume").state == "10"
    assert hass.states.get("sensor.living_room_source").state == "hdmi1"
    assert hass.states.get("binary_sensor.living_room_muted").state == STATE_OFF

    soundbar.volume = 25
    soundbar.function = "optical"
    soundbar.mute = "on"
    async_fire_time_changed(hass, dt_util.utcnow() + timedelta(seconds=11))
    await hass.async_block_till_done()

    assert hass.states.get("sensor.living_room_volume").state == "25"
    assert hass.states.get("sensor.living_room_source").state == "optical"
    assert hass.states.get("binary_sensor.living_room_muted").state == STATE_ON
