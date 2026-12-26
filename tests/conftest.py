"""Fixtures for the Samsung Soundbar tests."""

from __future__ import annotations

from collections.abc import Generator
import re
from unittest.mock import patch

import pytest

from custom_components.samsung_soundbar.api import SoundbarConnectionError


@pytest.fixture(autouse=True)
def auto_enable_custom_integrations(enable_custom_integrations):
    """Enable custom integrations in all tests."""
    return


def _xml(method: str, body: str) -> str:
    return (
        '<?xml version="1.0" encoding="UTF-8"?><UIC>'
        f"<method>{method}</method><version>1.0</version>"
        f'<response result="ok">{body}</response></UIC>'
    )


class FakeWamSoundbar:
    """Answers WAM requests like a Q90R would."""

    def __init__(self) -> None:
        self.power = "1"
        self.volume = 10
        self.mute = "off"
        self.function = "hdmi1"
        self.submode = ""
        self.online = True
        self.ports = {56001}
        self.sent: list[str] = []

    async def request(self, client, endpoint: str, command: str, timeout: float) -> str:
        if not self.online or client.port not in self.ports:
            raise SoundbarConnectionError("offline")
        self.sent.append(command)
        name = re.search(r"<name>(.*?)</name>", command).group(1)
        val = re.search(r'val="(.*?)"', command)
        match name:
            case "GetSpkName":
                return _xml("SpkName", "<spkname><![CDATA[Living room]]></spkname>")
            case "GetMainInfo":
                return _xml(
                    "MainInfo",
                    "<spkmodelname>HW-Q90R</spkmodelname>"
                    "<spkmacaddr>AA:BB:CC:DD:EE:FF</spkmacaddr>",
                )
            case "GetSoftwareVersion":
                return _xml(
                    "SoftwareVersion", "<displayversion>1001.2</displayversion>"
                )
            case "GetPowerStatus":
                return _xml("PowerStatus", f"<powerStatus>{self.power}</powerStatus>")
            case "GetFunc":
                return _xml(
                    "CurrentFunc",
                    f"<function>{self.function}</function><submode>{self.submode}</submode>",
                )
            case "GetVolume":
                # An unsolicited event first, like some firmwares send.
                if len(self.sent) % 2:
                    return _xml("MuteStatus", "<mute>off</mute>")
                return _xml("VolumeLevel", f"<volume>{self.volume}</volume>")
            case "GetMute":
                return _xml("MuteStatus", f"<mute>{self.mute}</mute>")
            case "GetRadioInfo":
                return _xml(
                    "RadioInfo",
                    "<title>NRK P3</title><thumbnail>http://img/p3.png</thumbnail>",
                )
            case "SetVolume":
                self.volume = int(val.group(1))
            case "SetMute":
                self.mute = val.group(1)
            case "SetFunc":
                self.function = val.group(1)
            case "SetPowerStatus":
                self.power = val.group(1)
        return _xml(name.replace("Set", ""), "")


@pytest.fixture
def soundbar() -> Generator[FakeWamSoundbar]:
    """Patch the WAM client to talk to a fake soundbar."""
    fake = FakeWamSoundbar()

    async def _request(self, endpoint, command, timeout, attempts=1):
        return await fake.request(self, endpoint, command, timeout)

    with (
        patch("custom_components.samsung_soundbar.api.WamClient._request", _request),
        patch(
            "custom_components.samsung_soundbar.api.IpControlClient._post",
            side_effect=SoundbarConnectionError("no"),
        ),
    ):
        yield fake
