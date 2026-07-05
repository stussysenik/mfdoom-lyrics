import sqlite3
from pathlib import Path

import numpy as np
import pytest

from doomsday_etl.embedding import serialize_vector
from doomsday_etl.model import Album, Artist, LyricLine, Track
from doomsday_etl.pack import (
    CoverageError,
    CoverageGate,
    DatasetBundle,
    TrackLyrics,
    build_db,
    content_hash,
    coverage_stats,
)


def _bundle(*, synced: bool = True) -> DatasetBundle:
    artist = Artist("art-doom", "MF DOOM", 0, True)
    album = Album("alb-mmfood", "art-doom", "Mm..Food", 2004, "http://cover", "album")
    track = Track("trk-hoecakes", "alb-mmfood", "Hoe Cakes", 1, 217000)
    t0, t1 = (1000, 2000) if synced else (None, None)
    lines = TrackLyrics(
        "trk-hoecakes",
        (
            LyricLine(0, "on doomsday", t0, t1),
            LyricLine(1, "ever since the womb", t1, 4000 if synced else None),
        ),
    )
    vec = serialize_vector(np.ones(384, dtype=np.float32))
    embeddings = {("trk-hoecakes", 0): vec, ("trk-hoecakes", 1): vec}
    return DatasetBundle((artist,), (album,), (track,), (lines,), embeddings)


def test_pack_is_deterministic(tmp_path: Path) -> None:
    b = _bundle()
    a = build_db(b, tmp_path / "a.db")
    c = build_db(b, tmp_path / "c.db")
    assert a == c                       # same inputs → identical dataset_sha256 (INV-7)
    assert content_hash(b) == a         # stored hash equals recomputed content hash


def test_hash_changes_when_a_timestamp_changes(tmp_path: Path) -> None:
    assert content_hash(_bundle(synced=True)) != content_hash(_bundle(synced=False))


def test_meta_and_rows_written(tmp_path: Path) -> None:
    sha = build_db(_bundle(), tmp_path / "d.db")
    conn = sqlite3.connect(tmp_path / "d.db")
    try:
        meta = dict(conn.execute("SELECT key,value FROM meta").fetchall())
        assert meta["dataset_sha256"] == sha
        assert meta["counts.lines"] == "2"
        assert meta["schema_version"] == "1"
        # FTS mirrors lyric_line and finds a known word.
        hit = conn.execute(
            "SELECT lyric_line.text FROM lyric_fts JOIN lyric_line ON lyric_line.id=lyric_fts.rowid"
            " WHERE lyric_fts MATCH 'doomsday'"
        ).fetchone()
        assert hit is not None and "doomsday" in hit[0]
        # embedding blob round-trips at the right size.
        blob = conn.execute("SELECT vec FROM line_embedding LIMIT 1").fetchone()[0]
        assert len(blob) == 1536
    finally:
        conn.close()


def test_coverage_stats_counts_only_lyric_bearing_tracks() -> None:
    lyric_artist = Artist("art-doom", "MF DOOM", 0, True)
    instrumental_artist = Artist("art-fingers", "Metal Fingers", 8, False)
    album = Album("alb", "art-doom", "Mm..Food", 2004, None, "album")
    inst_album = Album("alb-i", "art-fingers", "Special Herbs", 2002, None, "album")
    tracks = (
        Track("t-synced", "alb", "Hoe Cakes", 1, 217000),
        Track("t-plain", "alb", "Deep Fried Frenz", 2, 200000),
        Track("t-missing", "alb", "Kon Queso", 3, 190000),
        Track("t-instr", "alb-i", "Arrow Root", 1, 180000),  # not lyric-bearing → excluded
    )
    lyrics = (
        TrackLyrics("t-synced", (LyricLine(0, "on doomsday", 1000, 2000),)),
        TrackLyrics("t-plain", (LyricLine(0, "friends", None, None),)),
    )
    cov = coverage_stats(DatasetBundle((lyric_artist, instrumental_artist),
                                       (album, inst_album), tracks, lyrics))
    assert cov.total == 3          # three MF DOOM tracks; the instrumental-artist track excluded
    assert cov.with_lyrics == 2    # synced + plain
    assert cov.with_synced == 1    # only the synced one carries a timestamp


def test_coverage_gate_fails_loudly(tmp_path: Path) -> None:
    b = _bundle()
    # Empty out lyrics but keep a lyric-bearing artist+track → 0% coverage → must raise.
    starved = DatasetBundle(b.artists, b.albums, b.tracks, (), {})
    with pytest.raises(CoverageError):
        build_db(starved, tmp_path / "e.db", gate=CoverageGate(min_lyrics=0.9, min_synced=0.8))
