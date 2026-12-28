# Changelog

## 2.1.2

- IP control soundbars that only answer requests explicitly asking for JSON, like the HW-S60D, can now be added instead of failing with "cannot connect" (#25). Thanks to @Gorgue for the report and the fix.

## 2.1.1

- Commands to WAM soundbars (power, volume, mute, source) now wait up to 5 seconds for an answer instead of 2, and are sent once more if it doesn't come. Soundbars that answer slowly no longer make automations fail (#24). Thanks to @TheFes for the report.

## 2.1.0

- Optional Volume, Source, Muted and (on IP control soundbars) Sound mode sensors on the soundbar's device, for cards, history and statistics. They are disabled by default; enable them on the device page. Thanks to @calielc for the suggestion.

## 2.0.0

- Set up from the UI (Settings > Devices & services), with SSDP discovery. Existing YAML setups are imported automatically and keep their entity.
- Support for 2024+ soundbars through the local "IP control" API (port 1516), including sound modes.
- The port is detected automatically (55001, 56001 or 1516).
- Options for max volume, power control and the source list. The IP address can be changed with Reconfigure.
- The soundbar is now a device, with model, MAC address and firmware version.
- More robust parsing of the soundbar's XML answers: CDATA, and unrelated push events that arrive instead of the answer. Soundbars whose `GetFunc` never answers in Wi-Fi mode now show `wifi` as the source.
- Shows title, artist and artwork when streaming over Wi-Fi (TuneIn/DLNA), where the model supports it.
- `play_media` for audio URLs and media sources (e.g. TTS).
- Volume step (volume up/down) support.
- An unreachable soundbar is now `unavailable` instead of `off`.
- No longer needs the `xmltodict` package.

UI setup, discovery and the response handling build on ideas from pull requests by @yostinso and @calielc.
