"""The single impure network edge: rate-limited, retrying, cached HTTP → JSON.

Everything reusable and error-prone is factored into pure helpers (`seconds_until_allowed`,
plus the injected `RetryPolicy`) so the only untestable part is the thin `fetch_json` loop
that actually sleeps and talks to the socket. MusicBrainz mandates ≤1 req/s and a
descriptive User-Agent with contact info (INV-7) — both are enforced here.
"""

from __future__ import annotations

import json
import time
from typing import Any

import httpx

from .cache import DiskCache
from .retry import RetryPolicy

# Descriptive User-Agent with contact, per MusicBrainz policy (INV-7).
USER_AGENT = "doomsday-etl/0.1 ( itsmxzou@gmail.com )"
MUSICBRAINZ_MIN_INTERVAL_S = 1.0  # hard rule: at most one request per second


def seconds_until_allowed(last_request_ts: float | None, now_ts: float, min_interval_s: float) -> float:
    """Pure: how long to wait before the next request may fire (0.0 if already allowed)."""
    if last_request_ts is None:
        return 0.0
    elapsed = now_ts - last_request_ts
    return max(0.0, min_interval_s - elapsed)


class JsonFetcher:
    """Composes DiskCache + RetryPolicy + throttle into a cached JSON getter."""

    def __init__(
        self,
        cache: DiskCache,
        *,
        retry: RetryPolicy | None = None,
        min_interval_s: float = 0.0,
        timeout_s: float = 30.0,
        transport: httpx.BaseTransport | None = None,
    ) -> None:
        self._cache = cache
        self._retry = retry or RetryPolicy()
        self._min_interval_s = min_interval_s
        self._client = httpx.Client(
            headers={"User-Agent": USER_AGENT, "Accept": "application/json"},
            timeout=timeout_s,
            transport=transport,  # injectable so the impure edge is deterministically testable
        )
        self._last_request_ts: float | None = None

    def _throttle(self) -> None:
        wait = seconds_until_allowed(self._last_request_ts, time.monotonic(), self._min_interval_s)
        if wait > 0:
            time.sleep(wait)

    # Bytes cached for an expected-absent response (LRCLIB 404) — round-trips to None,
    # and keeps re-runs idempotent so a warm cache never re-hits a known-missing track.
    _ABSENT_SENTINEL = b"null"

    def _get_json(self, namespace: str, url: str, absent: frozenset[int]) -> Any:
        raw = self._cache.get(namespace, url)
        if raw is not None:
            return json.loads(raw)

        attempt = 0
        while True:
            attempt += 1
            self._throttle()
            self._last_request_ts = time.monotonic()
            try:
                response = self._client.get(url)
                status = response.status_code
            except httpx.TransportError:
                if self._retry.should_retry(attempt, None):
                    time.sleep(self._retry.delay_before_retry(attempt))
                    continue
                raise
            if status == 200:
                self._cache.put(namespace, url, response.content)
                return response.json()
            if status in absent:
                self._cache.put(namespace, url, self._ABSENT_SENTINEL)
                return None
            if self._retry.should_retry(attempt, status):
                time.sleep(self._retry.delay_before_retry(attempt))
                continue
            response.raise_for_status()

    def fetch_json(self, namespace: str, url: str) -> Any:
        """Fetch → parsed JSON. Raises on any non-200 that is not retried into a 200."""
        return self._get_json(namespace, url, frozenset())

    def fetch_json_optional(
        self, namespace: str, url: str, *, absent: frozenset[int] = frozenset({404})
    ) -> Any:
        """Like fetch_json, but returns None for an expected-absent status (LRCLIB 404 →
        fall back to search) instead of raising, negative-caching it for idempotency."""
        return self._get_json(namespace, url, absent)

    def close(self) -> None:
        self._client.close()
