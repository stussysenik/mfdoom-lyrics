"""Immutable domain model (DOP): generic frozen data, no hidden state, no behavior.

These mirror schema.sql rows. Stages transform tuples of these; nothing mutates in place.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class Artist:
    id: str
    name: str
    sort_order: int
    has_lyrics: bool


@dataclass(frozen=True, slots=True)
class Album:
    id: str
    artist_id: str
    title: str
    year: int | None
    cover_url: str | None
    kind: str  # 'album' | 'ep'


@dataclass(frozen=True, slots=True)
class Track:
    id: str
    album_id: str
    title: str
    position: int
    duration_ms: int | None
    isrc: str | None = None
    apple_music_id: str | None = None
    local_file: str | None = None


@dataclass(frozen=True, slots=True)
class LyricLine:
    """One lyric line. Timestamps are None for plain (unsynced) lyrics — jump disabled then."""

    line_index: int
    text: str
    t_start_ms: int | None
    t_end_ms: int | None
