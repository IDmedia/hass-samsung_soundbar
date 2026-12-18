from homeassistant.components.binary_sensor import BinarySensorEntity


async def async_setup_entry(hass, config_entry, async_add_entities):
  """Set up the mute sensor of a soundbar."""
  async_add_entities([MutedSensor(config_entry.runtime_data)])


class MutedSensor(BinarySensorEntity):
  """On when the soundbar is muted."""
  _attr_has_entity_name = True
  _attr_should_poll = False
  _attr_name = "Muted"
  _attr_icon = "mdi:volume-off"

  def __init__(self, device):
    self._device = device
    self._attr_unique_id = "{0}_muted".format(device.unique_id)
    self._attr_device_info = device.device_info

  async def async_added_to_hass(self):
    self.async_on_remove(self._device.async_add_listener(self.async_write_ha_state))

  @property
  def is_on(self):
    return self._device.is_volume_muted
