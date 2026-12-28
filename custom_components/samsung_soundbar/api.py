"""Clients for the local APIs of Samsung soundbars.

Two protocols are supported:

* WAM: the XML-over-HTTP API of the "Wireless Audio Multiroom" platform. Used by
  Wi-Fi soundbars and speakers from roughly 2016 to 2019 (HW-K/M/N/R series, e.g.
  HW-MS650, HW-K650, HW-Q90R). Listens on port 55001 or 56001.
* IP control: the JSON-RPC API over HTTPS of 2024 and newer soundbars (e.g.
  HW-Q990D, HW-Q800D, HW-S60D). Listens on port 1516 and must be enabled in the
  SmartThings app ("IP control").
"""

from __future__ import annotations

from abc import ABC, abstractmethod
import asyncio
from dataclasses import dataclass
import logging
from typing import Any
from urllib.parse import quote, urlencode
from xml.etree import ElementTree as ET

import aiohttp
from yarl import URL

from .const import (
    IP_CONTROL_PORT,
    IP_CONTROL_SOUND_MODES,
    IP_CONTROL_SOURCES,
    PROTOCOL_IP_CONTROL,
    PROTOCOL_WAM,
    WAM_DEFAULT_SOURCES,
    WAM_PORTS,
)

_LOGGER = logging.getLogger(__name__)


class SoundbarError(Exception):
    """Base error of the soundbar clients."""


class SoundbarConnectionError(SoundbarError):
    """The soundbar could not be reached or did not answer in time."""


class SoundbarResponseError(SoundbarError):
    """The soundbar answered, but not with what was expected."""


@dataclass(slots=True)
class SoundbarInfo:
    """Static information about a soundbar."""

    name: str | None = None
    model: str | None = None
    mac: str | None = None
    sw_version: str | None = None
    identifier: str | None = None


@dataclass(slots=True)
class SoundbarState:
    """The state of a soundbar at one point in time."""

    power: bool = True
    volume: int | None = None
    muted: bool | None = None
    source: str | None = None
    sound_mode: str | None = None
    media_title: str | None = None
    media_artist: str | None = None
    media_image_url: str | None = None


class SoundbarClient(ABC):
    """Common interface of the soundbar clients."""

    protocol: str
    supports_play_media = False
    supports_sound_mode = False
    default_sources: list[str] = []
    sound_modes: list[str] = []

    def __init__(self, host: str, port: int, session: aiohttp.ClientSession) -> None:
        """Initialize the client."""
        self.host = host
        self.port = port
        self._session = session

    @abstractmethod
    async def async_get_info(self) -> SoundbarInfo:
        """Return static information about the soundbar."""

    @abstractmethod
    async def async_get_state(self, power_options: bool) -> SoundbarState:
        """Return the current state of the soundbar."""

    @abstractmethod
    async def async_set_power(self, on: bool) -> None:
        """Turn the soundbar on or off."""

    @abstractmethod
    async def async_set_volume(self, volume: int) -> None:
        """Set the raw volume of the soundbar."""

    @abstractmethod
    async def async_set_mute(self, mute: bool) -> None:
        """Mute or unmute the soundbar."""

    @abstractmethod
    async def async_select_source(self, source: str) -> None:
        """Switch the input of the soundbar."""

    async def async_select_sound_mode(self, sound_mode: str) -> None:
        """Switch the sound mode of the soundbar."""
        raise NotImplementedError

    async def async_play_url(self, url: str) -> None:
        """Play an audio URL on the soundbar."""
        raise NotImplementedError


# --------------------------------------------------------------------------- #
# WAM (XML over HTTP)
# --------------------------------------------------------------------------- #

WAM_TIMEOUT = 2.0
# GetFunc never answers on some models while they play from Wi-Fi, so it gets
# a short timeout of its own.
WAM_FUNC_TIMEOUT = 1.0
WAM_RETRIES = 3
# Commands can take longer than reading the state: some models need close to two
# seconds for them, also when nothing is wrong.
WAM_SET_TIMEOUT = 5.0
WAM_SET_ATTEMPTS = 2


class WamClient(SoundbarClient):
    """Client for the WAM API (port 55001/56001)."""

    protocol = PROTOCOL_WAM
    supports_play_media = True
    default_sources = WAM_DEFAULT_SOURCES

    def __init__(self, host: str, port: int, session: aiohttp.ClientSession) -> None:
        """Initialize the client."""
        super().__init__(host, port, session)
        self._base = f"http://{host}:{port}"
        # The soundbar handles one request at a time.
        self._lock = asyncio.Lock()

    async def _request(
        self, endpoint: str, command: str, timeout: float, attempts: int = 1
    ) -> str:
        """Send a request, trying again if the soundbar does not answer properly.

        The lock is held for all attempts. Otherwise a newer command could be sent
        in between and then be undone by the second attempt of the older one.
        """
        async with self._lock:
            for attempt in range(1, attempts):
                try:
                    return await self._send(endpoint, command, timeout)
                except SoundbarConnectionError as err:
                    _LOGGER.debug("%s (attempt %d of %d)", err, attempt, attempts)
            return await self._send(endpoint, command, timeout)

    async def _send(self, endpoint: str, command: str, timeout: float) -> str:
        """Send a request once. The caller must hold the lock."""
        query = urlencode({"cmd": command}, quote_via=quote)
        url = URL(f"{self._base}/{endpoint}?{query}", encoded=True)
        _LOGGER.debug("WAM request %s %s", endpoint, command)
        try:
            # The soundbar can push events on a kept-alive connection, which
            # then show up as the answer to the next request. Close it.
            async with self._session.get(
                url,
                headers={"Connection": "close"},
                timeout=aiohttp.ClientTimeout(total=timeout),
            ) as resp:
                resp.raise_for_status()
                text = await resp.text(errors="replace")
        except (aiohttp.ClientError, TimeoutError) as err:
            raise SoundbarConnectionError(
                f"Error talking to {self.host}:{self.port}: {err!r}"
            ) from err
        _LOGGER.debug("WAM response %s", text)
        return text

    async def _get(
        self,
        endpoint: str,
        name: str,
        expected_method: str,
        *,
        timeout: float = WAM_TIMEOUT,
    ) -> ET.Element:
        """Run a Get command and return its <response> element.

        The soundbar sometimes answers with an unrelated event (for example a
        volume change) instead of the requested data. Such answers are skipped.
        """
        for attempt in range(WAM_RETRIES):
            text = await self._request(endpoint, f"<name>{name}</name>", timeout)
            try:
                root = ET.fromstring(text.strip())
            except ET.ParseError as err:
                raise SoundbarResponseError(f"Invalid XML from {name}") from err
            method = root.findtext("method")
            if method != expected_method:
                _LOGGER.debug(
                    "%s answered with %s instead of %s (attempt %d)",
                    name,
                    method,
                    expected_method,
                    attempt + 1,
                )
                continue
            response = root.find("response")
            if response is None or response.get("result") != "ok":
                raise SoundbarResponseError(f"{name} did not succeed")
            return response
        raise SoundbarResponseError(f"No {expected_method} answer to {name}")

    async def _set(self, endpoint: str, name: str, params: str = "") -> None:
        """Run a Set command.

        Sending it twice is safe, as all of them set an absolute value.
        """
        await self._request(
            endpoint,
            f"<name>{name}</name>{params}",
            WAM_SET_TIMEOUT,
            WAM_SET_ATTEMPTS,
        )

    @staticmethod
    def _text(element: ET.Element, tag: str) -> str | None:
        value = element.findtext(tag)
        if value is None:
            return None
        return value.strip() or None

    async def async_get_info(self) -> SoundbarInfo:
        """Return static information about the soundbar."""
        info = SoundbarInfo()
        response = await self._get("UIC", "GetSpkName", "SpkName")
        info.name = self._text(response, "spkname")
        try:
            main = await self._get("UIC", "GetMainInfo", "MainInfo")
        except SoundbarError:
            _LOGGER.debug("GetMainInfo is not supported by %s", self.host)
        else:
            info.model = self._text(main, "spkmodelname")
            info.mac = self._text(main, "spkmacaddr")
        try:
            version = await self._get("UIC", "GetSoftwareVersion", "SoftwareVersion")
        except SoundbarError:
            _LOGGER.debug("GetSoftwareVersion is not supported by %s", self.host)
        else:
            info.sw_version = self._text(version, "displayversion") or self._text(
                version, "version"
            )
        return info

    async def _get_source(self) -> tuple[str | None, str | None]:
        """Return the active function (input) and its submode."""
        try:
            response = await self._get(
                "UIC", "GetFunc", "CurrentFunc", timeout=WAM_FUNC_TIMEOUT
            )
        except SoundbarConnectionError:
            # Seen on e.g. the HW-Q900A: GetFunc does not answer in Wi-Fi mode,
            # while all other commands do.
            return "wifi", None
        return self._text(response, "function"), self._text(response, "submode")

    async def async_get_state(self, power_options: bool) -> SoundbarState:
        """Return the current state of the soundbar."""
        state = SoundbarState()
        if power_options:
            response = await self._get("UIC", "GetPowerStatus", "PowerStatus")
            state.power = self._text(response, "powerStatus") == "1"
            if not state.power:
                return state

        state.source, submode = await self._get_source()

        response = await self._get("UIC", "GetVolume", "VolumeLevel")
        volume = self._text(response, "volume")
        state.volume = int(volume) if volume and volume.isdigit() else None

        response = await self._get("UIC", "GetMute", "MuteStatus")
        state.muted = self._text(response, "mute") == "on"

        if state.source == "wifi":
            await self._update_media_info(state, submode)
        return state

    async def _update_media_info(
        self, state: SoundbarState, submode: str | None
    ) -> None:
        """Add what is playing from Wi-Fi. Best effort: not all models answer."""
        try:
            if submode == "cp":
                response = await self._get("CPM", "GetRadioInfo", "RadioInfo")
            else:
                response = await self._get(
                    "UIC", "GetMusicInfo", "MusicInfo", timeout=WAM_FUNC_TIMEOUT
                )
        except SoundbarError:
            return
        state.media_title = self._text(response, "title")
        state.media_artist = self._text(response, "artist")
        state.media_image_url = self._text(response, "thumbnail")

    async def async_set_power(self, on: bool) -> None:
        """Turn the soundbar on or off."""
        await self._set(
            "UIC",
            "SetPowerStatus",
            f'<p type="dec" name="powerStatus" val="{int(on)}"/>',
        )

    async def async_set_volume(self, volume: int) -> None:
        """Set the raw volume of the soundbar."""
        await self._set(
            "UIC", "SetVolume", f'<p type="dec" name="volume" val="{int(volume)}"/>'
        )

    async def async_set_mute(self, mute: bool) -> None:
        """Mute or unmute the soundbar."""
        value = "on" if mute else "off"
        await self._set("UIC", "SetMute", f'<p type="str" name="mute" val="{value}"/>')

    async def async_select_source(self, source: str) -> None:
        """Switch the input of the soundbar."""
        await self._set(
            "UIC", "SetFunc", f'<p type="str" name="function" val="{source}"/>'
        )

    async def async_play_url(self, url: str) -> None:
        """Play an audio URL on the soundbar."""
        params = (
            f'<p type="cdata" name="url" val="empty"><![CDATA[{url}]]></p>'
            '<p type="dec" name="buffersize" val="0"/>'
            '<p type="dec" name="seektime" val="0"/>'
            '<p type="dec" name="resume" val="1"/>'
        )
        # Not sent again on a timeout: that could start the audio a second time.
        await self._request(
            "UIC",
            f"<pwron>on</pwron><name>SetUrlPlayback</name>{params}",
            WAM_SET_TIMEOUT,
        )


# --------------------------------------------------------------------------- #
# IP control (JSON-RPC over HTTPS, 2024+ models)
# --------------------------------------------------------------------------- #

IP_CONTROL_TIMEOUT = 8.0
JSONRPC_METHOD_NOT_FOUND = -32601


class IpControlClient(SoundbarClient):
    """Client for the JSON-RPC "IP control" API (port 1516)."""

    protocol = PROTOCOL_IP_CONTROL
    supports_sound_mode = True
    default_sources = IP_CONTROL_SOURCES
    sound_modes = IP_CONTROL_SOUND_MODES

    def __init__(self, host: str, port: int, session: aiohttp.ClientSession) -> None:
        """Initialize the client. Certificates are not verified (self-signed)."""
        super().__init__(host, port, session)
        self._url = f"https://{host}:{port}/"
        self._token: str | None = None
        self._lock = asyncio.Lock()

    async def _post(self, payload: dict[str, Any]) -> Any:
        try:
            async with (
                self._lock,
                self._session.post(
                    self._url,
                    json=payload,
                    # Some models (HW-S60D) answer 400 to the default "*/*".
                    headers={"Accept": "application/json"},
                    ssl=False,
                    timeout=aiohttp.ClientTimeout(total=IP_CONTROL_TIMEOUT),
                ) as resp,
            ):
                resp.raise_for_status()
                data = await resp.json(content_type=None)
        except (aiohttp.ClientError, TimeoutError, ValueError) as err:
            raise SoundbarConnectionError(
                f"Error talking to {self.host}:{self.port}: {err!r}"
            ) from err
        if not isinstance(data, dict):
            raise SoundbarResponseError(f"Unexpected answer: {data!r}")
        if "error" in data:
            error = data["error"]
            code = error.get("code") if isinstance(error, dict) else None
            raise IpControlError(str(error), code)
        if "result" not in data:
            # A stale token gives a bare {"code": ..., "message": ...}.
            raise IpControlError(str(data), data.get("code"))
        return data["result"]

    async def _create_token(self) -> str:
        result = await self._post(
            {"jsonrpc": "2.0", "method": "createAccessToken", "id": 1}
        )
        try:
            self._token = result["AccessToken"]
        except (KeyError, TypeError) as err:
            raise SoundbarResponseError("No access token in answer") from err
        return self._token

    async def _call(self, method: str, **params: Any) -> Any:
        """Call a method, renewing the access token once if it was rejected.

        Each createAccessToken call invalidates the previous token, so another
        client (like the SmartThings app) can take ours away at any time.
        """
        for attempt in range(2):
            token = self._token or await self._create_token()
            payload = {
                "jsonrpc": "2.0",
                "method": method,
                "id": 1,
                "params": {**params, "AccessToken": token},
            }
            try:
                return await self._post(payload)
            except IpControlError as err:
                if err.code == JSONRPC_METHOD_NOT_FOUND or attempt:
                    raise
                self._token = None
        raise AssertionError("unreachable")

    async def _optional(self, method: str, key: str) -> Any:
        try:
            result = await self._call(method)
        except SoundbarResponseError:
            return None
        return result.get(key) if isinstance(result, dict) else None

    async def async_get_info(self) -> SoundbarInfo:
        """Return static information about the soundbar."""
        await self._call("powerControl")
        return SoundbarInfo(
            identifier=await self._optional("getIdentifier", "identifier")
        )

    async def async_get_state(self, power_options: bool) -> SoundbarState:
        """Return the current state of the soundbar."""
        state = SoundbarState()
        power = await self._call("powerControl")
        state.power = not power_options or power.get("power") == "powerOn"
        if not state.power:
            return state
        volume = await self._optional("getVolume", "volume")
        state.volume = int(volume) if volume is not None else None
        muted = await self._optional("getMute", "mute")
        state.muted = bool(muted) if muted is not None else None
        state.source = await self._optional("inputSelectControl", "inputSource")
        state.sound_mode = await self._optional("soundModeControl", "soundMode")
        return state

    async def async_set_power(self, on: bool) -> None:
        """Turn the soundbar on or off."""
        await self._call("powerControl", power="powerOn" if on else "powerOff")

    async def async_set_volume(self, volume: int) -> None:
        """Set the raw volume of the soundbar."""
        try:
            await self._call("volumeControl", volume=int(volume))
        except IpControlError as err:
            if err.code != JSONRPC_METHOD_NOT_FOUND:
                raise
            # Some models only accept the volume keys of the remote.
            current = int((await self._call("getVolume"))["volume"])
            key = "VOL_UP" if volume > current else "VOL_DOWN"
            for _ in range(abs(int(volume) - current)):
                await self._call("remoteKeyControl", remoteKey=key)

    async def async_set_mute(self, mute: bool) -> None:
        """Mute or unmute the soundbar."""
        try:
            await self._call("muteControl", mute=mute)
        except IpControlError as err:
            if err.code != JSONRPC_METHOD_NOT_FOUND:
                raise
            if bool((await self._call("getMute"))["mute"]) != mute:
                await self._call("remoteKeyControl", remoteKey="MUTE")

    async def async_select_source(self, source: str) -> None:
        """Switch the input of the soundbar."""
        await self._call("inputSelectControl", inputSource=source)

    async def async_select_sound_mode(self, sound_mode: str) -> None:
        """Switch the sound mode of the soundbar."""
        await self._call("soundModeControl", soundMode=sound_mode)


class IpControlError(SoundbarResponseError):
    """A JSON-RPC error answer."""

    def __init__(self, message: str, code: int | None) -> None:
        """Initialize the error."""
        super().__init__(message)
        self.code = code


# --------------------------------------------------------------------------- #
# Helpers
# --------------------------------------------------------------------------- #


def create_client(
    protocol: str,
    host: str,
    port: int,
    session: aiohttp.ClientSession,
) -> SoundbarClient:
    """Create the client for a protocol."""
    if protocol == PROTOCOL_IP_CONTROL:
        return IpControlClient(host, port, session)
    return WamClient(host, port, session)


async def async_detect(
    host: str,
    session: aiohttp.ClientSession,
    candidates: list[tuple[str, int]],
) -> tuple[SoundbarClient, SoundbarInfo]:
    """Find which protocol and port a soundbar answers on.

    Raises SoundbarConnectionError if none of the candidates answer.
    """
    for protocol, port in candidates:
        client = create_client(protocol, host, port, session)
        try:
            info = await client.async_get_info()
        except SoundbarError as err:
            _LOGGER.debug("%s on %s:%s does not answer: %s", protocol, host, port, err)
            continue
        return client, info
    raise SoundbarConnectionError(f"No supported soundbar API found on {host}")


def detection_candidates(port: int | None) -> list[tuple[str, int]]:
    """Return the protocol/port pairs to try, the given port first."""
    if port is not None:
        protocol = PROTOCOL_IP_CONTROL if port == IP_CONTROL_PORT else PROTOCOL_WAM
        return [(protocol, port)]
    return [
        *((PROTOCOL_WAM, wam_port) for wam_port in WAM_PORTS),
        (PROTOCOL_IP_CONTROL, IP_CONTROL_PORT),
    ]
