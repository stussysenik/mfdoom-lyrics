"""MusicBrainz discography stage — parsing is pure; the network edge is isolated.

The 9 personas are a fixed input (MBIDs verified in design.md). `parse_release_groups`
and `parse_release_tracks` are pure JSON→domain functions, unit-tested against fixtures.
The live fetch (1 req/s, mandatory User-Agent, RetryPolicy, disk cache — INV-7) lives in a
thin driver that composes those pure functions; it is the only impure code here.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any

from .model import Album, Artist, Track


@dataclass(frozen=True, slots=True)
class Persona:
    artist_id: str
    name: str
    sort_order: int
    has_lyrics: bool

    def to_artist(self) -> Artist:
        return Artist(self.artist_id, self.name, self.sort_order, self.has_lyrics)


# Fixed roster (design.md). Order defines display sort_order.
ROSTER: tuple[Persona, ...] = (
    Persona("188711ed-c99b-439c-844a-ca831f63a727", "MF DOOM", 0, True),
    Persona("4e024037-14b7-4aea-99ad-c6ace63b9620", "Madvillain", 1, True),
    Persona("2aa5bd46-43ba-4a09-9c7e-20b07036db51", "Viktor Vaughn", 2, True),
    Persona("343ce4fa-54b3-47b8-bd27-b379cf50f7ff", "King Geedorah", 3, True),
    Persona("be0cb2f2-71c3-4e95-a584-c19248951ff4", "DANGERDOOM", 4, True),
    Persona("543edda0-d61e-4698-97fa-1f34a1322d20", "KMD", 5, True),
    Persona("edc0f73d-6290-4d11-ae34-6b447f850162", "JJ DOOM", 6, True),
    Persona("d37ba334-7141-4a16-9e27-4c511143ac72", "NehruvianDOOM", 7, True),
    Persona("2a827687-f114-46fe-9e5d-74acb7d33995", "Metal Fingers", 8, False),
)

_BASE = "https://musicbrainz.org/ws/2"
# Secondary types that mark a release-group we do NOT ship (only official studio albums/EPs).
_EXCLUDED_SECONDARY = frozenset(
    {"compilation", "live", "soundtrack", "remix", "dj-mix", "mixtape/street", "demo", "bootleg"}
)


def release_group_url(artist_id: str) -> str:
    return f"{_BASE}/release-group?artist={artist_id}&type=album|ep&fmt=json&limit=100"


def releases_url(release_group_id: str) -> str:
    """Browse every release in a release-group, so canonical_release_id can pick one."""
    return f"{_BASE}/release?release-group={release_group_id}&fmt=json&limit=100"


def release_url(release_id: str) -> str:
    return f"{_BASE}/release/{release_id}?inc=recordings+isrcs&fmt=json"


def cover_url(release_group_id: str) -> str:
    return f"https://coverartarchive.org/release-group/{release_group_id}/front-500"


def _year(date: str | None) -> int | None:
    if not date or len(date) < 4 or not date[:4].isdigit():
        return None
    return int(date[:4])


def parse_release_groups(payload: Mapping[str, Any], artist_id: str) -> list[Album]:
    """Official studio albums/EPs only — drop anything carrying an excluded secondary type."""
    albums: list[Album] = []
    for rg in payload.get("release-groups", []):
        secondary = {s.lower() for s in rg.get("secondary-types", []) or []}
        if secondary & _EXCLUDED_SECONDARY:
            continue
        primary = (rg.get("primary-type") or "").lower()
        if primary not in {"album", "ep"}:
            continue
        rg_id = rg["id"]
        albums.append(
            Album(
                id=rg_id,
                artist_id=artist_id,
                title=rg.get("title", ""),
                year=_year(rg.get("first-release-date")),
                cover_url=cover_url(rg_id),
                kind=primary,
            )
        )
    return albums


def _first_isrc(recording: Mapping[str, Any]) -> str | None:
    isrcs = recording.get("isrcs") or []
    return isrcs[0] if isrcs else None


def parse_release_tracks(payload: Mapping[str, Any], album_id: str) -> list[Track]:
    """Flatten a release's media→tracks into ordered Track rows for the given album."""
    tracks: list[Track] = []
    position = 0
    media: Sequence[Mapping[str, Any]] = payload.get("media", []) or []
    for medium in media:
        for entry in medium.get("tracks", []) or []:
            position += 1  # global 1-based order across discs
            recording = entry.get("recording", {}) or {}
            length = entry.get("length") or recording.get("length")
            tracks.append(
                Track(
                    id=recording.get("id") or entry.get("id", ""),
                    album_id=album_id,
                    title=recording.get("title") or entry.get("title", ""),
                    position=position,
                    duration_ms=int(length) if length is not None else None,
                    isrc=_first_isrc(recording),
                )
            )
    return tracks


def canonical_release_id(payload: Mapping[str, Any]) -> str | None:
    """Pick one Official release to represent a release-group: earliest date, then lowest id.

    Official-only is how "studio albums/EPs, not bootlegs" is enforced: MusicBrainz marks
    bootleg/promo pressings via release `status`, not release-group secondary-types, so a
    group whose every release is unofficial yields None and drops out of the discography.
    """
    releases = [r for r in (payload.get("releases") or []) if r.get("status") == "Official"]
    if not releases:
        return None
    chosen = min(releases, key=lambda r: (r.get("date") or "9999", r.get("id", "")))
    chosen_id = chosen.get("id")
    return chosen_id if isinstance(chosen_id, str) else None
