"""Tests for the HTTP requests of the IP control client."""

from __future__ import annotations

from typing import Any

from custom_components.samsung_soundbar.api import IpControlClient


class FakeResponse:
    """A successful JSON-RPC answer."""

    async def __aenter__(self) -> FakeResponse:
        return self

    async def __aexit__(self, *args: object) -> None:
        return None

    def raise_for_status(self) -> None:
        """Do nothing: the status is always 200."""

    async def json(self, content_type: str | None) -> dict[str, Any]:
        """Return the body."""
        return {"jsonrpc": "2.0", "id": 1, "result": {"AccessToken": "t1"}}


class FakeSession:
    """Records the headers of each request."""

    def __init__(self) -> None:
        self.headers: list[dict[str, str]] = []

    def post(self, url, *, headers=None, **kwargs) -> FakeResponse:
        """Record a request."""
        self.headers.append(headers or {})
        return FakeResponse()


async def test_asks_for_json() -> None:
    """Some soundbars answer 400 if JSON isn't explicitly accepted (#25)."""
    session = FakeSession()
    await IpControlClient("10.0.0.7", 1516, session).async_get_info()
    assert session.headers
    assert all(h.get("Accept") == "application/json" for h in session.headers)
