from pathlib import Path

import httpx

from doomsday_etl.cache import DiskCache
from doomsday_etl.http import (
    MUSICBRAINZ_MIN_INTERVAL_S,
    USER_AGENT,
    JsonFetcher,
    seconds_until_allowed,
)


def test_user_agent_carries_contact() -> None:
    # MusicBrainz requires a descriptive UA with contact info (INV-7).
    assert "doomsday-etl" in USER_AGENT and "@" in USER_AGENT


def test_musicbrainz_rate_is_one_per_second() -> None:
    assert MUSICBRAINZ_MIN_INTERVAL_S == 1.0


def test_throttle_math() -> None:
    # First request: no wait.
    assert seconds_until_allowed(None, now_ts=100.0, min_interval_s=1.0) == 0.0
    # 0.4s after last, 1s interval → wait 0.6s.
    assert abs(seconds_until_allowed(100.0, 100.4, 1.0) - 0.6) < 1e-9
    # Already past the interval → no wait.
    assert seconds_until_allowed(100.0, 102.0, 1.0) == 0.0


def test_fetch_json_optional_returns_none_and_negative_caches_404(tmp_path: Path) -> None:
    calls: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(str(request.url))
        return httpx.Response(404, json={"code": 404, "name": "TrackNotFound"})

    fetcher = JsonFetcher(DiskCache(tmp_path), transport=httpx.MockTransport(handler))
    try:
        url = "https://lrclib.net/api/get?track_name=missing"
        assert fetcher.fetch_json_optional("lrclib-get", url) is None
        assert fetcher.fetch_json_optional("lrclib-get", url) is None  # served from neg-cache
        assert len(calls) == 1  # second call never touched the network
    finally:
        fetcher.close()


def test_fetch_json_returns_and_caches_payload(tmp_path: Path) -> None:
    calls: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(str(request.url))
        return httpx.Response(200, json={"ok": True})

    fetcher = JsonFetcher(DiskCache(tmp_path), transport=httpx.MockTransport(handler))
    try:
        assert fetcher.fetch_json("mb", "https://x/y")["ok"] is True
        assert fetcher.fetch_json("mb", "https://x/y")["ok"] is True  # cache hit
        assert len(calls) == 1
    finally:
        fetcher.close()
