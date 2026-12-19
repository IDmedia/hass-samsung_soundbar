Samsung Soundbar
============
Control volume, and source of your multiroom device like Samsung Soundbar K650, HW-MS650 or Q90R. This is a fork of macbury's [ha_samsung_multi_room](https://github.com/macbury/ha_samsung_multi_room) working on the latest version of Home Assistant.

## Installation using HACS (Recommended)
1. Navigate to HACS and add a custom repository  
    **URL:** https://github.com/IDmedia/hass-samsung_soundbar  
    **Category:** Integration
2. Install module as usual
3. Restart Home Assistant

## Configuration
The integration is configured from the UI. YAML configuration is no longer supported.

1. Go to **Settings > Devices & services > Add integration**.
2. Search for **Samsung Soundbar**.
3. Fill in the dialog.

A soundbar found on your network by SSDP is also offered for setup automatically.

| Field | Default | Required | Description
| --- | --- | --- | ---
| Host | | yes | The ip of your soundbar.
| Name | Samsung Soundbar | no | Name of the media player.
| Port | 56001 | no | The port which the soundbar uses. My Q90R uses 56001, but the port might differ, try 55001.
| Max volume | 100 | no | Limit the max volume. 0 or 100 means no limit.
| Enable power control | true | no | Enable or disable the power options

## Reconfigure
To change the host, name, port, max volume or power control of a soundbar, open **Settings > Devices & services > Samsung Soundbar**, open the three-dot menu of the entry and choose **Reconfigure**. It shows the same dialog as the setup. The soundbar reloads when you save.

## Device and entities
Each soundbar is added as one device (manufacturer Samsung) with these entities:

| Entity | Description
| --- | ---
| Media player | Volume, mute, source and, with power control, on/off.
| Volume (sensor) | The current volume as the soundbar shows it.
| Source (sensor) | The current input, for example `optical` or `hdmi1`.
| Muted (binary sensor) | On when the soundbar is muted.

## Migrating from YAML
Remove the `platform: samsung_soundbar` entry from the `media_player:` section of your `configuration.yaml`, restart Home Assistant, then add the soundbar from the UI. The entity id can change, so check your automations.

# Sources

* soundshare - this is tv
* bt - bluetooth
* aux
* optical
* hdmi

# Api support
Based on information gathered from: https://github.com/bacl/WAM_API_DOC/blob/master/API_Methods.md