"""Tests for how the WAM client handles slow and failing answers."""

from __future__ import annotations

import asyncio

import aiohttp
import pytest

from custom_components.samsung_soundbar.api import (
    WAM_SET_TIMEOUT,
    WAM_TIMEOUT,
    SoundbarConnectionError,
    WamClient,
)


class FakeResponse:
    """An answer of the soundbar, or the error raised instead."""

    def __init__(self, error: Exception | None) -> None:
        self._error = error

    async def __aenter__(self) -> FakeResponse:
        await asyncio.sleep(0)
        if self._error:
            raise self._error
        return self

    async def __aexit__(self, *args: object) -> None:
        return None

    def raise_for_status(self) -> None:
        """Do nothing: the status is always 200."""

    async def text(self, errors: str) -> str:
        """Return the body."""
        return "<UIC/>"


class FakeSession:
    """Fails with the given errors first, then answers."""

    def __init__(self, *errors: Exception) -> None:
        self._errors = list(errors)
        self.urls: list[str] = []
        self.timeouts: list[float] = []

    def get(self, url, headers, timeout) -> FakeResponse:
        """Record a request."""
        self.urls.append(url.query["cmd"])
        self.timeouts.append(timeout.total)
        return FakeResponse(self._errors.pop(0) if self._errors else None)


def _client(session: FakeSession) -> WamClient:
    return WamClient("10.0.0.5", 55001, session)


@pytest.mark.parametrize(
    "error", [TimeoutError(), aiohttp.ClientPayloadError("Data after close")]
)
async def test_command_is_sent_again(error: Exception) -> None:
    """A command without a proper answer is sent once more."""
    session = FakeSession(error)
    await _client(session).async_set_volume(10)
    assert len(session.urls) == 2
    assert session.urls[0] == session.urls[1]
    assert session.timeouts == [WAM_SET_TIMEOUT] * 2


async def test_command_fails_after_two_attempts() -> None:
    """The error is still reported when the soundbar stays silent."""
    session = FakeSession(TimeoutError(), TimeoutError(), TimeoutError())
    with pytest.raises(SoundbarConnectionError):
        await _client(session).async_set_power(True)
    assert len(session.urls) == 2


async def test_newer_command_wins() -> None:
    """A second attempt does not undo a command given after it."""
    session = FakeSession(TimeoutError())
    client = _client(session)
    await asyncio.gather(client.async_set_volume(10), client.async_set_volume(20))
    assert ['val="20"' in url for url in session.urls] == [False, False, True]


async def test_play_url_is_sent_once() -> None:
    """Playback is not started twice."""
    session = FakeSession(TimeoutError())
    with pytest.raises(SoundbarConnectionError):
        await _client(session).async_play_url("http://10.0.0.2/tts.mp3")
    assert session.timeouts == [WAM_SET_TIMEOUT]


async def test_polling_is_sent_once() -> None:
    """Reading the state keeps its short timeout and single attempt."""
    session = FakeSession(TimeoutError())
    with pytest.raises(SoundbarConnectionError):
        await _client(session).async_get_state(True)
    assert session.timeouts == [WAM_TIMEOUT]
