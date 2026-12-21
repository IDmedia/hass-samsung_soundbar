Samsung Soundbar
============
Control power, volume, mute and source of Samsung Wi-Fi soundbars and multiroom speakers from Home Assistant, locally. Originally a fork of macbury's [ha_samsung_multi_room](https://github.com/macbury/ha_samsung_multi_room).

## Supported devices
The integration speaks two local APIs and picks the right one by itself:

| API | Models | Port |
| --- | --- | --- |
| WAM (Wireless Audio Multiroom) | Wi-Fi soundbars and speakers from about 2016 to 2019, e.g. HW-K650, HW-MS650, HW-Q90R, HW-Q900A | 55001 or 56001 |
| IP control (JSON-RPC) | 2024 and newer, e.g. HW-Q990D, HW-Q800D, HW-QS730D, HW-S800D, HW-S700D, HW-S60D, HW-LS60D | 1516 |

* For IP control, first turn on **IP control** for the soundbar in the SmartThings app. Some models or firmwares don't have the option.
* Models from about 2020 to 2023 (e.g. HW-Q950T, HW-Q990B, HW-Q990C) have neither API. Use the built-in [SmartThings](https://www.home-assistant.io/integrations/smartthings/) integration for them.
* The maintainer uses an HW-Q90R. Other models were added from what is known about their APIs, and IP control (2024+ models) is experimental. Please open an issue to report whether your model works.

## Installation using HACS (Recommended)
1. Navigate to HACS and add a custom repository  
    **URL:** https://github.com/IDmedia/hass-samsung_soundbar  
    **Category:** Integration
2. Install module as usual
3. Restart Home Assistant

## Configuration
Go to **Settings > Devices & services > Add integration** and pick **Samsung Soundbar**. Enter the IP address of the soundbar. Leave the port empty to find it automatically. Soundbars found on your network with SSDP are offered for setup automatically.

Click **Configure** on the integration to change:

| Option | Default | Description
| --- | --- | ---
| Max volume | 40 | The soundbar volume that 100% in Home Assistant maps to.
| Power control | on | Read the power state and allow turning the soundbar on and off. Turn it off for models that don't support it.
| Sources | aux, bt, digital, hdmi1, hdmi2, optical, wifi | The inputs in the source list. Which inputs exist depends on the model (see below). You can also type your own.

To change the IP address later, choose **Reconfigure** in the menu of the entry.

## Entities
Each soundbar is one device with a media player. Volume, source, mute and sound mode are attributes of the media player, so you can use them in automations without extra entities. For example, add a **State** trigger in the automation editor, pick the soundbar and set **Attribute** to *Source* and **To** to `hdmi1`.

For cards, history graphs and statistics that need an entity of their own, the device also has these sensors. They are **disabled by default**. Enable them on the device page under **Settings > Devices & services**:

| Entity | Value
| --- | ---
| Volume | The soundbar's own volume level (not scaled by max volume)
| Source | The current input, e.g. `hdmi1`
| Muted | On while the soundbar is muted
| Sound mode | The current sound mode (IP control soundbars only)

## Migrating from YAML
You don't need to do anything right away. On the next restart, your `media_player: - platform: samsung_soundbar` setup is imported into the UI with the same name, max volume and power option. If you set a `unique_id`, the existing entity (and its history) is kept. Without one, the new entity gets the same entity id as before (`media_player.<name>`).

Home Assistant then shows a repair notice. Remove the YAML entry and restart to clear it.

## Sources
WAM soundbars use these source names. Not every model has all of them:

* `hdmi1`, `hdmi2` (or `hdmi` on single-HDMI models)
* `digital` / `optical` - optical input (some models report it as `digital`)
* `arc` - HDMI ARC
* `soundshare` - TV SoundConnect / soundshare
* `bt` - Bluetooth
* `aux`, `usb`, `coaxial`
* `wifi` - streaming over Wi-Fi

IP control soundbars use `HDMI_IN1`, `HDMI_IN2`, `E_ARC`, `ARC`, `D_IN`, `BT` and `WIFI_IDLE`, and also support sound modes.

## Playing media
On WAM soundbars, `media_player.play_media` plays an audio URL or a media source item (e.g. text-to-speech). Not every model supports it.

## API documentation
* WAM: https://github.com/bacl/WAM_API_DOC/blob/master/API_Methods.md
