"""Tests for Samsung Soundbar media player setup."""
from unittest.mock import AsyncMock, MagicMock, patch

from custom_components.samsung_soundbar.media_player import MultiRoomApi

from homeassistant.const import CONF_HOST, CONF_NAME

from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.samsung_soundbar.const import (
  DOMAIN,
  DEFAULT_NAME,
  DEFAULT_PORT,
  DEFAULT_MAX_VOLUME,
  DEFAULT_POWER_OPTIONS,
  CONF_PORT,
  CONF_MAX_VOLUME,
  CONF_POWER_OPTIONS,
)

BASE_ENTRY_DATA = {
  CONF_HOST: "192.168.1.100",
  CONF_NAME: DEFAULT_NAME,
  CONF_PORT: DEFAULT_PORT,
  CONF_MAX_VOLUME: int(DEFAULT_MAX_VOLUME),
  CONF_POWER_OPTIONS: DEFAULT_POWER_OPTIONS,
}


async def _setup_entry(hass, data):
  """Helper: set up a config entry and return the created entities."""
  entry = MockConfigEntry(domain=DOMAIN, unique_id=data[CONF_HOST], data=data)
  entities = []

  with patch("custom_components.samsung_soundbar.media_player.async_get_clientsession"):
    from custom_components.samsung_soundbar.media_player import async_setup_entry, create_device
    entry.runtime_data = create_device(hass, entry)
    await async_setup_entry(hass, entry, lambda e, *_: entities.extend(e))

  return entities


async def test_max_volume_applied_when_nonzero(hass):
  """When max_volume is between 1-99, the entity uses that value."""
  entities = await _setup_entry(hass, {**BASE_ENTRY_DATA, CONF_MAX_VOLUME: 25})
  assert entities[0]._max_volume == 25


async def test_max_volume_100_when_zero(hass):
  """When max_volume is 0 (no limit), the entity uses 100."""
  entities = await _setup_entry(hass, {**BASE_ENTRY_DATA, CONF_MAX_VOLUME: 0})
  assert entities[0]._max_volume == 100


async def test_max_volume_100_when_100(hass):
  """When max_volume is 100 (no limit), the entity uses 100."""
  entities = await _setup_entry(hass, {**BASE_ENTRY_DATA, CONF_MAX_VOLUME: 100})
  assert entities[0]._max_volume == 100


# --- Volume scaling ---

async def test_set_volume_scales_by_max_volume(hass):
  """set_volume_level sends volume * max_volume to the device."""
  entities = await _setup_entry(hass, {**BASE_ENTRY_DATA, CONF_MAX_VOLUME: 40})
  entity = entities[0]
  entity.api.set_volume = AsyncMock()

  await entity.async_set_volume_level(0.5)

  entity.api.set_volume.assert_called_once_with(20.0)


async def test_update_scales_volume_from_device(hass):
  """async_update divides raw device volume by the configured max_volume (40)."""
  entities = await _setup_entry(hass, {**BASE_ENTRY_DATA, CONF_MAX_VOLUME: 40})
  entity = entities[0]
  entity.api.get_state = AsyncMock(return_value="1")
  entity.api.get_source = AsyncMock(return_value=["hdmi1", False])
  entity.api.get_volume = AsyncMock(return_value=["10"])
  entity.api.get_muted = AsyncMock(return_value=False)

  await entity.async_update()

  assert entity._volume == 0.25


# --- MultiRoomApi ---

def _make_api(xml_response):
  """Return a MultiRoomApi whose session returns the given XML string."""
  mock_response = MagicMock()
  mock_response.text = AsyncMock(return_value=xml_response)
  session = MagicMock()
  session.get = AsyncMock(return_value=mock_response)
  return MultiRoomApi("192.168.1.100", "56001", session, None)


async def test_get_speaker_name_plain(hass):
  """get_speaker_name returns the name when it is a plain string."""
  api = _make_api("<UIC><response result='ok'><spkname>Office Soundbar</spkname></response></UIC>")
  result = await api.get_speaker_name()
  assert result == ["Office Soundbar"]


async def test_get_speaker_name_cdata(hass):
  """get_speaker_name strips CDATA wrapper and returns the bare name."""
  api = _make_api("<UIC><response result='ok'><spkname><![CDATA[Office Soundbar]]></spkname></response></UIC>")
  result = await api.get_speaker_name()
  assert result == ["Office Soundbar"]

async def test_update_scales_volume_from_device_nondefault_max(hass):
  """async_update scaling works correctly with a non-default max_volume."""
  entities = await _setup_entry(hass, {**BASE_ENTRY_DATA, CONF_MAX_VOLUME: 60})
  entity = entities[0]
  entity.api.get_state = AsyncMock(return_value="1")
  entity.api.get_source = AsyncMock(return_value=["hdmi1", False])
  entity.api.get_volume = AsyncMock(return_value=["15"])
  entity.api.get_muted = AsyncMock(return_value=False)

  await entity.async_update()

  assert entity._volume == 0.25


# --- Device, sensors and mute ---

async def test_device_info(hass):
  """The media player belongs to a Samsung device named after the entry."""
  entity = (await _setup_entry(hass, BASE_ENTRY_DATA))[0]
  info = entity.device_info
  assert info["manufacturer"] == "Samsung"
  assert info["name"] == DEFAULT_NAME
  assert (DOMAIN, entity.unique_id) in info["identifiers"]


async def test_sensors_share_the_device_and_follow_the_player(hass):
  """Volume, source and mute sensors sit on the same device and update with the player."""
  from custom_components.samsung_soundbar.sensor import VolumeSensor, SourceSensor
  from custom_components.samsung_soundbar.binary_sensor import MutedSensor

  entity = (await _setup_entry(hass, BASE_ENTRY_DATA))[0]
  sensors = [VolumeSensor(entity), SourceSensor(entity), MutedSensor(entity)]
  for sensor in sensors:
    assert sensor.device_info == entity.device_info
    sensor.async_write_ha_state = MagicMock()
    entity.async_add_listener(sensor.async_write_ha_state)
  assert len({s.unique_id for s in sensors}) == 3

  entity.api.get_state = AsyncMock(return_value="1")
  entity.api.get_source = AsyncMock(return_value=["optical", False])
  entity.api.get_volume = AsyncMock(return_value=["10"])
  entity.api.get_muted = AsyncMock(return_value=True)
  await entity.async_update()

  volume, source, muted = sensors
  assert volume.native_value == 10
  assert source.native_value == "optical"
  assert muted.is_on is True
  for sensor in sensors:
    sensor.async_write_ha_state.assert_called_once()


async def test_listener_can_be_removed(hass):
  """A removed listener is not called again."""
  entity = (await _setup_entry(hass, BASE_ENTRY_DATA))[0]
  callback = MagicMock()
  remove = entity.async_add_listener(callback)
  remove()
  entity._notify_listeners()
  callback.assert_not_called()


async def test_update_clears_mute(hass):
  """async_update sets muted back to False when the soundbar is not muted."""
  entity = (await _setup_entry(hass, BASE_ENTRY_DATA))[0]
  entity._muted = True
  entity.api.get_state = AsyncMock(return_value="1")
  entity.api.get_source = AsyncMock(return_value=["hdmi1", False])
  entity.api.get_volume = AsyncMock(return_value=["10"])
  entity.api.get_muted = AsyncMock(return_value=False)
  await entity.async_update()
  assert entity.is_volume_muted is False


async def test_get_muted_reads_the_response(hass):
  """get_muted is True for on and False for off."""
  on = _make_api("<UIC><response result='ok'><mute>on</mute></response></UIC>")
  off = _make_api("<UIC><response result='ok'><mute>off</mute></response></UIC>")
  assert await on.get_muted() is True
  assert await off.get_muted() is False


async def test_entry_creates_device_with_four_entities(hass):
  """A full setup registers one device with the player, volume, source and mute entities."""
  from homeassistant.helpers import device_registry as dr, entity_registry as er

  entry = MockConfigEntry(domain=DOMAIN, unique_id="192.168.1.100:56001", data=BASE_ENTRY_DATA)
  entry.add_to_hass(hass)
  api = "custom_components.samsung_soundbar.media_player.MultiRoomApi"
  with patch(f"{api}.get_state", AsyncMock(return_value="1")), \
       patch(f"{api}.get_source", AsyncMock(return_value=["optical", False])), \
       patch(f"{api}.get_volume", AsyncMock(return_value=["12"])), \
       patch(f"{api}.get_muted", AsyncMock(return_value=True)):
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    devices = dr.async_entries_for_config_entry(dr.async_get(hass), entry.entry_id)
    assert len(devices) == 1
    assert devices[0].manufacturer == "Samsung"

    entities = er.async_entries_for_device(er.async_get(hass), devices[0].id)
    assert sorted(e.domain for e in entities) == ["binary_sensor", "media_player", "sensor", "sensor"]

    states = {e.domain + ":" + (e.original_name or ""): hass.states.get(e.entity_id) for e in entities}
    assert states["sensor:Volume"].state == "12"
    assert states["sensor:Source"].state == "optical"
    assert states["binary_sensor:Muted"].state == "on"

    assert await hass.config_entries.async_unload(entry.entry_id)
