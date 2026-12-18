from homeassistant.components.sensor import SensorEntity, SensorStateClass


async def async_setup_entry(hass, config_entry, async_add_entities):
  """Set up the volume and source sensors of a soundbar."""
  device = config_entry.runtime_data
  async_add_entities([VolumeSensor(device), SourceSensor(device)])


class SoundbarSensor(SensorEntity):
  """Base class: a sensor that follows the media player of the same soundbar."""
  _attr_has_entity_name = True
  _attr_should_poll = False

  def __init__(self, device, key):
    self._device = device
    self._attr_unique_id = "{0}_{1}".format(device.unique_id, key)
    self._attr_device_info = device.device_info

  async def async_added_to_hass(self):
    self.async_on_remove(self._device.async_add_listener(self.async_write_ha_state))


class VolumeSensor(SoundbarSensor):
  """The volume as the soundbar shows it."""
  _attr_name = "Volume"
  _attr_icon = "mdi:volume-high"
  _attr_state_class = SensorStateClass.MEASUREMENT

  def __init__(self, device):
    super().__init__(device, "volume")

  @property
  def native_value(self):
    return self._device.raw_volume


class SourceSensor(SoundbarSensor):
  """The input the soundbar plays now."""
  _attr_name = "Source"
  _attr_icon = "mdi:import"

  def __init__(self, device):
    super().__init__(device, "source")

  @property
  def native_value(self):
    return self._device.source
