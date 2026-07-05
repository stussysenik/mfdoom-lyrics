"""Live ETL stages 1–2: discography (MusicBrainz) → lyrics (LRCLIB), over the disk cache.

Thin impure orchestration that composes the *pure* parsers (musicbrainz, lrclib, lrc). The
only impurity is the injected fetcher; pass a fake and both stages run offline against
fixtures. Every fetch is disk-cached, so a warm cache re-runs deterministically (INV-7).
The coverage gate that fails the run loudly lives in `pack.build_db`.
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from typing import Any

from .lrclib import get_url, lyrics_for_track, search_url
from .model import Album, Artist, Track
from .musicbrainz import (
    ROSTER,
    Persona,
    canonical_release_id,
    parse_release_groups,
    parse_release_tracks,
    release_group_url,
    release_url,
    releases_url,
)
from .pack import DatasetBundle, TrackLyrics, coverage_stats

# (namespace, url) -> parsed JSON. The optional variant returns None for an absent resource.
Fetch = Callable[[str, str], Any]
FetchOptional = Callable[[str, str], Any]


@dataclass(frozen=True, slots=True)
class Discography:
    artists: tuple[Artist, ...]
    albums: tuple[Album, ...]
    tracks: tuple[Track, ...]


@dataclass(frozen=True, slots=True)
class Lyrics:
    """Stage-2 output: resolved lyric lines, plus the tracks LRCLIB confirms are instrumental.

    `instrumental_ids` are tracks LRCLIB explicitly flags `instrumental: true` — they provably
    carry no lyrics, so coverage must drop them from its denominator rather than score them as
    misses. It is an authoritative external signal, not our own guess.
    """

    tracks: tuple[TrackLyrics, ...]
    instrumental_ids: frozenset[str]


def collect_discography(fetch: Fetch, roster: Sequence[Persona] = ROSTER) -> Discography:
    """Stage 1: each persona → studio release-groups → canonical release → ordered tracks."""
    artists: list[Artist] = []
    albums: list[Album] = []
    tracks: list[Track] = []
    for persona in roster:
        artists.append(persona.to_artist())
        rg_payload = fetch("mb-release-group", release_group_url(persona.artist_id))
        for album in parse_release_groups(rg_payload, persona.artist_id):
            release_id = canonical_release_id(fetch("mb-release", releases_url(album.id)))
            if release_id is None:
                continue  # no Official release → bootleg/promo-only group, not shipped
            albums.append(album)
            tracks.extend(
                parse_release_tracks(fetch("mb-release", release_url(release_id)), album.id)
            )
    return Discography(tuple(artists), tuple(albums), tuple(tracks))


def dedupe_recordings(disc: Discography) -> Discography:
    """One track row per MusicBrainz recording — its earliest release is its canonical home.

    A recording reissued across releases (a bonus cut that later gets its own EP; overlapping
    Special Herbs volumes and their combined reissues) otherwise appears under several albums
    with the same recording id. The schema keys lyrics/embeddings/features on `track.id` and
    declares it PRIMARY KEY, so the id must be unique. We keep the placement on the earliest
    release (year, then album id, then position) and drop the later ones; an album left with no
    tracks (e.g. a bonus EP fully absorbed by the deluxe album) drops out entirely.
    """
    album_year = {al.id: al.year for al in disc.albums}

    def rank(t: Track) -> tuple[int, str, int]:
        return (album_year.get(t.album_id) or 9999, t.album_id, t.position)

    best: dict[str, Track] = {}
    for t in disc.tracks:
        cur = best.get(t.id)
        if cur is None or rank(t) < rank(cur):
            best[t.id] = t
    kept_tracks = tuple(t for t in disc.tracks if best[t.id] is t)
    non_empty = {t.album_id for t in kept_tracks}
    kept_albums = tuple(al for al in disc.albums if al.id in non_empty)
    return Discography(disc.artists, kept_albums, kept_tracks)


def collect_lyrics(fetch_optional: FetchOptional, disc: Discography) -> Lyrics:
    """Stage 2: for every lyric-bearing track, LRCLIB get→search fallback → parsed lines.

    Tracks that resolve lyrics are emitted; tracks LRCLIB confirms instrumental are recorded
    separately (they carry no lyrics by nature). A track that resolves neither is left out of
    both — a genuine miss — so it correctly drags coverage down.
    """
    lyric_artist_ids = {a.id for a in disc.artists if a.has_lyrics}
    artist_name = {a.id: a.name for a in disc.artists}
    album_by_id = {al.id: al for al in disc.albums}

    out: list[TrackLyrics] = []
    instrumental: set[str] = set()
    for track in disc.tracks:
        album = album_by_id.get(track.album_id)
        if album is None or album.artist_id not in lyric_artist_ids:
            continue
        artist = artist_name[album.artist_id]
        duration_s = track.duration_ms // 1000 if track.duration_ms is not None else None

        get_payload = fetch_optional("lrclib-get", get_url(artist, track.title, album.title, duration_s))
        result = lyrics_for_track(get_payload, None, duration_s)
        if not (result.lines or result.instrumental):  # nothing exact → widen to search
            search_payload = fetch_optional("lrclib-search", search_url(artist, track.title))
            result = lyrics_for_track(get_payload, search_payload, duration_s)
        if result.lines:
            out.append(TrackLyrics(track.id, result.lines))
        elif result.instrumental:
            instrumental.add(track.id)
    return Lyrics(tuple(out), frozenset(instrumental))


def curate(disc: Discography, lyrics: Lyrics, min_album_lyrics: float = 0.5) -> tuple[Discography, Lyrics]:
    """Keep only lyric-bearing releases: drop a lyric-artist album if fewer than
    `min_album_lyrics` of its tracks resolved lyrics.

    This is the content-derived filter for what MusicBrainz metadata cannot express: the
    instrumental beat-tapes (Special Herbs) and remix EPs (MetalFace Petersen) are tagged as
    plain albums/EPs with no distinguishing secondary-type, yet LRCLIB has no lyrics for their
    tracklists — so they score below the floor and self-drop. It is a mechanical rule, not a
    hand-curated list. Instrumental-persona albums (`has_lyrics=False`, e.g. Metal Fingers) are
    browse-only and always kept; the coverage gate never counts them.
    """
    lyric_artist_ids = {a.id for a in disc.artists if a.has_lyrics}
    with_lines = {tl.track_id for tl in lyrics.tracks}
    total: dict[str, int] = defaultdict(int)
    resolved: dict[str, int] = defaultdict(int)
    for t in disc.tracks:
        total[t.album_id] += 1
        if t.id in with_lines:
            resolved[t.album_id] += 1

    def keep(al: Album) -> bool:
        if al.artist_id not in lyric_artist_ids:
            return True  # instrumental persona → browse-only, never gated
        n = total[al.id]
        return bool(n) and resolved[al.id] / n >= min_album_lyrics

    kept_ids = {al.id for al in disc.albums if keep(al)}
    kept_albums = tuple(al for al in disc.albums if al.id in kept_ids)
    kept_tracks = tuple(t for t in disc.tracks if t.album_id in kept_ids)
    kept_track_ids = {t.id for t in kept_tracks}
    kept_lyrics = tuple(tl for tl in lyrics.tracks if tl.track_id in kept_track_ids)
    kept_instrumental = frozenset(i for i in lyrics.instrumental_ids if i in kept_track_ids)
    return (
        Discography(disc.artists, kept_albums, kept_tracks),
        Lyrics(kept_lyrics, kept_instrumental),
    )


def coverage_report(bundle: DatasetBundle, required_albums: Sequence[str]) -> dict[str, Any]:
    """A machine-readable summary of what stages 1–2 produced (G1 + G2 verification)."""
    cov = coverage_stats(bundle)
    # Case-insensitive: MusicBrainz owns the canonical casing (e.g. "MM..FOOD"), so a
    # human-written required title ("Mm..Food") must still match. Fold both sides.
    have = {al.title.casefold() for al in bundle.albums}
    missing_required = [title for title in required_albums if title.casefold() not in have]
    return {
        "counts": {
            "artists": len(bundle.artists),
            "albums": len(bundle.albums),
            "tracks": len(bundle.tracks),
            "tracks_with_lyrics": cov.with_lyrics,
        },
        "coverage": {
            "lyric_bearing_tracks": cov.total,
            "with_lyrics": cov.with_lyrics,
            "with_synced": cov.with_synced,
            "lyrics_frac": round(cov.lyrics_frac, 4),
            "synced_frac": round(cov.synced_frac, 4),
        },
        "required_albums_present": len(missing_required) == 0,
        "required_albums_missing": missing_required,
    }
