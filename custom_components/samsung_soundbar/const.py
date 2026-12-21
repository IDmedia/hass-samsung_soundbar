"""Constants for the Samsung Soundbar integration."""

from __future__ import annotations

from datetime import timedelta
from typing import Final

DOMAIN: Final = "samsung_soundbar"
MANUFACTURER: Final = "Samsung"

CONF_MAX_VOLUME: Final = "max_volume"
CONF_POWER_OPTIONS: Final = "power_options"
CONF_PROTOCOL: Final = "protocol"
CONF_SOURCES: Final = "sources"

PROTOCOL_WAM: Final = "wam"
PROTOCOL_IP_CONTROL: Final = "ip_control"

DEFAULT_NAME: Final = "Samsung Soundbar"
DEFAULT_MAX_VOLUME: Final = 40
DEFAULT_POWER_OPTIONS: Final = True

# The WAM API listens on 55001 on older models and on 56001 on newer ones.
WAM_PORTS: Final = (56001, 55001)
IP_CONTROL_PORT: Final = 1516

SCAN_INTERVAL: Final = timedelta(seconds=10)

# Sources the integration has always offered on WAM soundbars. Kept as the
# default so existing automations keep working.
WAM_DEFAULT_SOURCES: Final = [
    "aux",
    "bt",
    "digital",
    "hdmi1",
    "hdmi2",
    "optical",
    "wifi",
]

# Every source value seen on WAM soundbars and speakers. Which of them a model
# accepts differs, so users can pick theirs in the options.
WAM_KNOWN_SOURCES: Final = [
    "arc",
    "aux",
    "bt",
    "coaxial",
    "digital",
    "hdmi",
    "hdmi1",
    "hdmi2",
    "optical",
    "soundshare",
    "usb",
    "wifi",
]

# Sources of the JSON-RPC "IP control" API of 2024+ soundbars.
IP_CONTROL_SOURCES: Final = [
    "ARC",
    "BT",
    "D_IN",
    "E_ARC",
    "HDMI_IN1",
    "HDMI_IN2",
    "WIFI_IDLE",
]

IP_CONTROL_SOUND_MODES: Final = [
    "ADAPTIVE",
    "CLEARVOICE",
    "DTS_VIRTUAL_X",
    "GAME",
    "MOVIE",
    "MUSIC",
    "STANDARD",
    "SURROUND",
]
