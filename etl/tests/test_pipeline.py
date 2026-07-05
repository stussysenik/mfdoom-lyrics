"""Stages 1–2 orchestration, driven entirely by fake fetchers (no network)."""

from __future__ import annotations

from typing import Any

from doomsday_etl.model import Album, Artist, LyricLine, Track
from doomsday_etl.musicbrainz import Persona
from doomsday_etl.pipeline import (
    Discography,
    Lyrics,
    collect_discography,
    collect_lyrics,
    coverage_report,
    curate,
)
from doomsday_etl.pack import DatasetBundle, TrackLyrics

_ROSTER = (Persona("art1", "MF DOOM", 0, True),)

_MB_ROUTES: dict[str, Any] = {
    "release-group?artist": {
        "release-groups": [
            {"id": "rg1", "title": "Operation: Doomsday", "primary-type": "Album",
             "secondary-types": [], "first-release-date": "1999-10-19"},
        ]
    },
    "release?release-group=rg1": {
        "releases": [{"id": "rel1", "date": "1999-10-19", "status": "Official"}]
    },
    "release/rel1": {
        "media": [{"tracks": [
            {"recording": {"id": "t1", "title": "Doomsday", "length": 200000}},
            {"recording": {"id": "t2", "title": "Rhymes Like Dimes", "length": 240000}},
        ]}]
    },
}


def _mb_fetch(namespace: str, url: str) -> Any:
    for key, payload in _MB_ROUTES.items():
        if key in url:
            return payload
    raise KeyError(url)


def test_collect_discography_walks_rg_release_tracks() -> None:
    disc = collect_discography(_mb_fetch, roster=_ROSTER)
    assert [a.name for a in disc.artists] == ["MF DOOM"]
    assert [al.title for al in disc.albums] == ["Operation: Doomsday"]
    assert [t.title for t in disc.tracks] == ["Doomsday", "Rhymes Like Dimes"]
    assert [t.position for t in disc.tracks] == [1, 2]


def _disc() -> Discography:
    return collect_discography(_mb_fetch, roster=_ROSTER)


def test_collect_lyrics_get_hit_yields_synced_lines() -> None:
    def fetch_optional(namespace: str, url: str) -> Any:
        if "/get?" in url:
            return {"syncedLyrics": "[00:01.00]on doomsday\n[00:02.00]ever since the womb",
                    "duration": 200}
        return None

    lyrics = collect_lyrics(fetch_optional, _disc())
    by_track = {tl.track_id: tl for tl in lyrics.tracks}
    assert by_track["t1"].lines[0].text == "on doomsday"
    assert by_track["t1"].lines[0].t_start_ms == 1000  # synced timing survived the round trip


def test_collect_lyrics_falls_back_to_search_when_get_absent() -> None:
    def fetch_optional(namespace: str, url: str) -> Any:
        if "/get?" in url:
            return None  # LRCLIB 404 → None
        if "/search?" in url:
            return [{"syncedLyrics": "[00:03.50]all caps when you spell the man name",
                     "duration": 240}]
        return None

    lyrics = collect_lyrics(fetch_optional, _disc())
    texts = {ln.text for tl in lyrics.tracks for ln in tl.lines}
    assert "all caps when you spell the man name" in texts


def test_collect_lyrics_records_lrclib_confirmed_instrumental() -> None:
    # LRCLIB's `instrumental: true` is authoritative — the track is captured as instrumental,
    # not emitted as lyrics and not left a silent miss.
    def fetch_optional(namespace: str, url: str) -> Any:
        if "/get?" in url:
            return {"instrumental": True}
        return None

    lyrics = collect_lyrics(fetch_optional, _disc())
    assert lyrics.tracks == ()
    assert lyrics.instrumental_ids == frozenset({"t1", "t2"})


def test_dedupe_recordings_keeps_earliest_release_and_drops_empty_album() -> None:
    from doomsday_etl.pipeline import dedupe_recordings

    artist = Artist("art1", "DANGERDOOM", 0, True)
    albums = (
        Album("mouse", "art1", "The Mouse and the Mask", 2005, None, "album"),
        Album("occult", "art1", "Occult Hymn", 2006, None, "ep"),  # bonus EP, fully absorbed
    )
    tracks = (
        Track("r-uniq", "mouse", "Sofa King", 1, 200000),
        Track("r-shared", "mouse", "Korn Dogz", 18, 90000),       # earliest home
        Track("r-shared", "occult", "Korn Dogz", 4, 90000),       # reissue → dropped
    )
    disc = dedupe_recordings(Discography((artist,), albums, tracks))
    assert [t.album_id for t in disc.tracks] == ["mouse", "mouse"]  # both under earliest
    assert len(disc.tracks) == 2                                    # the reissue row is gone
    assert {al.id for al in disc.albums} == {"mouse"}               # empty Occult Hymn dropped


def test_curate_drops_low_coverage_release_keeps_canonical() -> None:
    artist = Artist("art1", "MF DOOM", 0, True)
    fingers = Artist("art2", "Metal Fingers", 8, False)  # instrumental persona → always kept
    albums = (
        Album("good", "art1", "MM..FOOD", 2004, None, "album"),        # 2/2 lyrics → kept
        Album("beat", "art1", "Special Herbs", 2002, None, "album"),   # 0/2 lyrics → dropped
        Album("inst", "art2", "Special Herbs 3", 2003, None, "album"), # non-lyric persona → kept
    )
    tracks = (
        Track("g1", "good", "Hoe Cakes", 1, 200000),
        Track("g2", "good", "Deep Fried Frenz", 2, 200000),
        Track("b1", "beat", "Arrow Root", 1, 180000),
        Track("b2", "beat", "Zatar", 2, 180000),
        Track("i1", "inst", "Bergamot", 1, 180000),
    )
    disc = Discography((artist, fingers), albums, tracks)
    lyrics = Lyrics(
        (TrackLyrics("g1", (LyricLine(0, "cakes", 1, 2),)),
         TrackLyrics("g2", (LyricLine(0, "frenz", 1, 2),))),
        frozenset({"b1"}),  # one beat track confirmed instrumental
    )
    kept_disc, kept_lyrics = curate(disc, lyrics, min_album_lyrics=0.5)
    kept_titles = {al.title for al in kept_disc.albums}
    assert kept_titles == {"MM..FOOD", "Special Herbs 3"}  # beat tape dropped, persona kept
    assert {t.id for t in kept_disc.tracks} == {"g1", "g2", "i1"}
    assert kept_lyrics.instrumental_ids == frozenset()  # dropped track's instr id pruned


def test_coverage_stats_excludes_confirmed_instrumental_from_denominator() -> None:
    artist = Artist("art1", "MF DOOM", 0, True)
    album = Album("alb", "art1", "MM..FOOD", 2004, None, "album")
    tracks = (
        Track("t-lyr", "alb", "Hoe Cakes", 1, 200000),
        Track("t-inst", "alb", "Interlude", 2, 60000),  # confirmed instrumental → not a miss
    )
    bundle = DatasetBundle(
        (artist,), (album,), tracks,
        (TrackLyrics("t-lyr", (LyricLine(0, "cakes", 1, 2),)),),
        instrumental_track_ids=frozenset({"t-inst"}),
    )
    from doomsday_etl.pack import coverage_stats

    cov = coverage_stats(bundle)
    assert cov.total == 1        # instrumental track excluded from denominator, not counted as miss
    assert cov.with_lyrics == 1
    assert cov.lyrics_frac == 1.0


def test_coverage_report_flags_missing_required_album() -> None:
    disc = _disc()
    bundle = DatasetBundle(disc.artists, disc.albums, disc.tracks, ())
    report = coverage_report(bundle, ("Operation: Doomsday", "Madvillainy"))
    assert report["required_albums_present"] is False
    assert report["required_albums_missing"] == ["Madvillainy"]
    assert report["counts"]["tracks"] == 2


def test_coverage_report_matches_required_album_case_insensitively() -> None:
    # MusicBrainz returns "MM..FOOD"; the required list is written "Mm..Food". Must match.
    disc = Discography(
        artists=(Persona("art1", "MF DOOM", 0, True).to_artist(),),
        albums=(Album("rg1", "art1", "MM..FOOD", 2004, None, "album"),),
        tracks=(),
    )
    bundle = DatasetBundle(disc.artists, disc.albums, disc.tracks, ())
    report = coverage_report(bundle, ("Mm..Food",))
    assert report["required_albums_present"] is True
    assert report["required_albums_missing"] == []
