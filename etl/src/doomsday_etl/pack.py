"""Deterministic packer — builds doom.db from cached rows (INV-7).

Determinism is achieved at the LOGICAL level: `dataset_sha256` is a content hash over a
canonical, length-prefixed serialization of every row in a fixed table/row order. It does
not depend on SQLite's internal page layout, so it is stable across machines and SQLite
versions, and — because it is computed from content, not file bytes — it can be stored
inside `meta` without altering its own value. Same cached inputs → identical hash.

A coverage gate fails the pack loudly if lyric coverage falls below the doctrine's floor.
"""

from __future__ import annotations

import hashlib
import sqlite3
from dataclasses import dataclass, field
from pathlib import Path

from . import SCHEMA_VERSION
from .model import Album, Artist, LyricLine, Track


def default_schema_path() -> Path:
    return Path(__file__).resolve().parents[2] / "schema.sql"


@dataclass(frozen=True, slots=True)
class TrackLyrics:
    track_id: str
    lines: tuple[LyricLine, ...]


@dataclass(frozen=True, slots=True)
class DatasetBundle:
    artists: tuple[Artist, ...]
    albums: tuple[Album, ...]
    tracks: tuple[Track, ...]
    lyrics: tuple[TrackLyrics, ...] = ()
    # line embeddings: (track_id, line_index) -> serialized 1536-byte blob
    embeddings: dict[tuple[str, int], bytes] = field(default_factory=dict)
    # tracks LRCLIB confirms instrumental — excluded from the coverage denominator (they
    # provably have no lyrics), not stored in the DB, and not part of `content_hash`.
    instrumental_track_ids: frozenset[str] = frozenset()


@dataclass(frozen=True, slots=True)
class CoverageGate:
    """Minimum fraction of lyric-bearing tracks that must carry lyrics / synced lyrics."""

    min_lyrics: float = 0.90
    # LRCLIB's synced-lyric coverage for this underground catalog tops out ~65% (measured over
    # the full 411-track live fetch — the founding "full catalog is synced" assumption held only
    # for the popular-track sample). 0.60 is the honest floor; unsynced lines stay searchable via
    # FTS, they just can't drive jump-to-timestamp. This is a regression guard, not the ideal.
    min_synced: float = 0.60


class CoverageError(RuntimeError):
    pass


@dataclass(frozen=True, slots=True)
class Coverage:
    """Raw lyric-coverage counts over lyric-bearing tracks (denominator = `total`)."""

    total: int
    with_lyrics: int
    with_synced: int

    @property
    def lyrics_frac(self) -> float:
        return self.with_lyrics / self.total if self.total else 0.0

    @property
    def synced_frac(self) -> float:
        return self.with_synced / self.total if self.total else 0.0


def coverage_stats(bundle: DatasetBundle) -> Coverage:
    """Pure: how many lyric-bearing tracks carry any / synced lyrics. No gate, no raise."""
    lyric_artist_ids = {a.id for a in bundle.artists if a.has_lyrics}
    album_artist = {al.id: al.artist_id for al in bundle.albums}
    lyric_track_ids = [
        t.id
        for t in bundle.tracks
        if album_artist.get(t.album_id) in lyric_artist_ids
        and t.id not in bundle.instrumental_track_ids
    ]
    by_track = {tl.track_id: tl.lines for tl in bundle.lyrics}
    with_lyrics = sum(1 for tid in lyric_track_ids if by_track.get(tid))
    with_synced = sum(
        1
        for tid in lyric_track_ids
        if any(ln.t_start_ms is not None for ln in by_track.get(tid, ()))
    )
    return Coverage(len(lyric_track_ids), with_lyrics, with_synced)


def _h_str(h: "hashlib._Hash", s: str | None) -> None:
    b = b"" if s is None else s.encode("utf-8")
    h.update(len(b).to_bytes(4, "little"))  # length prefix removes concatenation ambiguity
    h.update(b)


def _h_int(h: "hashlib._Hash", n: int | None) -> None:
    # tag present/absent so None is distinct from 0
    h.update(b"\x00" if n is None else b"\x01")
    if n is not None:
        h.update(n.to_bytes(8, "little", signed=True))


def content_hash(bundle: DatasetBundle) -> str:
    h = hashlib.sha256()
    _h_int(h, SCHEMA_VERSION)

    for a in sorted(bundle.artists, key=lambda x: x.id):
        _h_str(h, a.id); _h_str(h, a.name); _h_int(h, a.sort_order); _h_int(h, int(a.has_lyrics))
    for al in sorted(bundle.albums, key=lambda x: x.id):
        _h_str(h, al.id); _h_str(h, al.artist_id); _h_str(h, al.title)
        _h_int(h, al.year); _h_str(h, al.cover_url); _h_str(h, al.kind)
    for t in sorted(bundle.tracks, key=lambda x: x.id):
        _h_str(h, t.id); _h_str(h, t.album_id); _h_str(h, t.title); _h_int(h, t.position)
        _h_int(h, t.duration_ms); _h_str(h, t.isrc); _h_str(h, t.apple_music_id); _h_str(h, t.local_file)
    for tl in sorted(bundle.lyrics, key=lambda x: x.track_id):
        _h_str(h, tl.track_id)
        for ln in tl.lines:  # already ordered by line_index
            _h_int(h, ln.line_index); _h_str(h, ln.text)
            _h_int(h, ln.t_start_ms); _h_int(h, ln.t_end_ms)
    for (track_id, line_index) in sorted(bundle.embeddings):
        _h_str(h, track_id); _h_int(h, line_index)
        h.update(bundle.embeddings[(track_id, line_index)])
    return h.hexdigest()


def _check_coverage(bundle: DatasetBundle, gate: CoverageGate) -> dict[str, str]:
    cov = coverage_stats(bundle)
    if cov.total == 0:
        return {"coverage.lyrics": "n/a", "coverage.synced": "n/a"}
    if cov.lyrics_frac < gate.min_lyrics:
        raise CoverageError(f"lyric coverage {cov.lyrics_frac:.1%} < {gate.min_lyrics:.0%}")
    if cov.synced_frac < gate.min_synced:
        raise CoverageError(f"synced coverage {cov.synced_frac:.1%} < {gate.min_synced:.0%}")
    return {"coverage.lyrics": f"{cov.lyrics_frac:.4f}", "coverage.synced": f"{cov.synced_frac:.4f}"}


def build_db(
    bundle: DatasetBundle,
    out_path: Path,
    *,
    schema_sql: str | None = None,
    gate: CoverageGate | None = None,
) -> str:
    """Build doom.db deterministically. Returns dataset_sha256. Raises CoverageError if short."""
    coverage = _check_coverage(bundle, gate or CoverageGate())
    dataset_sha = content_hash(bundle)
    schema = schema_sql if schema_sql is not None else default_schema_path().read_text()

    out_path.parent.mkdir(parents=True, exist_ok=True)
    if out_path.exists():
        out_path.unlink()  # fresh build → no stale pages
    conn = sqlite3.connect(out_path)
    try:
        conn.execute("PRAGMA page_size=4096")  # fixed layout
        conn.executescript(schema)

        conn.executemany(
            "INSERT INTO artist(id,name,sort_order,has_lyrics) VALUES(?,?,?,?)",
            [(a.id, a.name, a.sort_order, int(a.has_lyrics))
             for a in sorted(bundle.artists, key=lambda x: x.id)],
        )
        conn.executemany(
            "INSERT INTO album(id,artist_id,title,year,cover_url,kind) VALUES(?,?,?,?,?,?)",
            [(al.id, al.artist_id, al.title, al.year, al.cover_url, al.kind)
             for al in sorted(bundle.albums, key=lambda x: x.id)],
        )
        conn.executemany(
            "INSERT INTO track(id,album_id,title,position,duration_ms,isrc,apple_music_id,local_file)"
            " VALUES(?,?,?,?,?,?,?,?)",
            [(t.id, t.album_id, t.title, t.position, t.duration_ms, t.isrc, t.apple_music_id, t.local_file)
             for t in sorted(bundle.tracks, key=lambda x: x.id)],
        )

        line_rowid: dict[tuple[str, int], int] = {}
        next_id = 1
        for tl in sorted(bundle.lyrics, key=lambda x: x.track_id):
            for ln in tl.lines:
                conn.execute(
                    "INSERT INTO lyric_line(id,track_id,line_index,t_start_ms,t_end_ms,text)"
                    " VALUES(?,?,?,?,?,?)",
                    (next_id, tl.track_id, ln.line_index, ln.t_start_ms, ln.t_end_ms, ln.text),
                )
                conn.execute("INSERT INTO lyric_fts(rowid,text) VALUES(?,?)", (next_id, ln.text))
                line_rowid[(tl.track_id, ln.line_index)] = next_id
                next_id += 1

        for (track_id, line_index) in sorted(bundle.embeddings):
            rowid = line_rowid.get((track_id, line_index))
            if rowid is None:
                raise ValueError(f"embedding for unknown line {(track_id, line_index)}")
            conn.execute(
                "INSERT INTO line_embedding(line_id,vec) VALUES(?,?)",
                (rowid, bundle.embeddings[(track_id, line_index)]),
            )

        meta = {
            "schema_version": str(SCHEMA_VERSION),
            "dataset_sha256": dataset_sha,
            "counts.artists": str(len(bundle.artists)),
            "counts.albums": str(len(bundle.albums)),
            "counts.tracks": str(len(bundle.tracks)),
            "counts.lines": str(next_id - 1),
            **coverage,
        }
        conn.executemany(
            "INSERT INTO meta(key,value) VALUES(?,?)", sorted(meta.items())
        )
        conn.commit()
    finally:
        conn.close()
    return dataset_sha
