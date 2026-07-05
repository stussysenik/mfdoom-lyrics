"""LRCLIB lyrics stage — pure selection logic; parsing delegates to lrc.py.

`get` (exact artist+title+album+duration) is tried first; `search` is the fallback. The
selection of the best candidate and the synced/plain/instrumental decision are pure and
fixture-tested. Turning the chosen text into timestamped lines is lrc.parse_lrc.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any
from urllib.parse import urlencode

from .lrc import parse_lrc, parse_plain
from .model import LyricLine

_BASE = "https://lrclib.net/api"


@dataclass(frozen=True, slots=True)
class LyricsResult:
    lines: tuple[LyricLine, ...]
    synced: bool
    instrumental: bool


def get_url(artist: str, title: str, album: str, duration_s: int | None) -> str:
    params: dict[str, str] = {"artist_name": artist, "track_name": title, "album_name": album}
    if duration_s is not None:
        params["duration"] = str(duration_s)
    return f"{_BASE}/get?" + urlencode(params)


def search_url(artist: str, title: str) -> str:
    return f"{_BASE}/search?" + urlencode({"artist_name": artist, "track_name": title})


def _to_result(record: Mapping[str, Any]) -> LyricsResult:
    if record.get("instrumental"):
        return LyricsResult(lines=(), synced=False, instrumental=True)
    synced = record.get("syncedLyrics")
    if synced:
        duration = record.get("duration")
        duration_ms = int(duration * 1000) if isinstance(duration, (int, float)) else None
        return LyricsResult(tuple(parse_lrc(synced, duration_ms)), synced=True, instrumental=False)
    plain = record.get("plainLyrics")
    if plain:
        return LyricsResult(tuple(parse_plain(plain)), synced=False, instrumental=False)
    return LyricsResult(lines=(), synced=False, instrumental=False)


def choose_from_search(
    results: Sequence[Mapping[str, Any]], target_duration_s: int | None
) -> LyricsResult:
    """Best candidate: prefer synced, then closest duration. Empty if nothing usable."""
    if not results:
        return LyricsResult(lines=(), synced=False, instrumental=False)

    def rank(rec: Mapping[str, Any]) -> tuple[int, float]:
        has_synced = 0 if rec.get("syncedLyrics") else 1  # synced first
        if target_duration_s is None:
            return (has_synced, 0.0)
        dur = rec.get("duration")
        gap = abs(float(dur) - target_duration_s) if isinstance(dur, (int, float)) else 1e9
        return (has_synced, gap)

    return _to_result(min(results, key=rank))


def lyrics_for_track(
    get_payload: Mapping[str, Any] | None,
    search_payload: Sequence[Mapping[str, Any]] | None,
    target_duration_s: int | None,
) -> LyricsResult:
    """Compose get→search fallback into one decision (pure)."""
    if get_payload:
        result = _to_result(get_payload)
        if result.lines or result.instrumental:
            return result
    return choose_from_search(search_payload or [], target_duration_s)
