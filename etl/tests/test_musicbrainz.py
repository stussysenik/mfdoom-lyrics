from doomsday_etl.musicbrainz import (
    ROSTER,
    canonical_release_id,
    parse_release_groups,
    parse_release_tracks,
    release_group_url,
    releases_url,
)


def test_roster_has_nine_personas_one_instrumental() -> None:
    assert len(ROSTER) == 9
    assert sum(1 for p in ROSTER if not p.has_lyrics) == 1  # Metal Fingers
    assert [p.sort_order for p in ROSTER] == list(range(9))  # stable display order


def test_url_shape() -> None:
    url = release_group_url("188711ed-c99b-439c-844a-ca831f63a727")
    assert "type=album|ep" in url and "fmt=json" in url
    browse = releases_url("rg-abc")
    assert "release-group=rg-abc" in browse and "fmt=json" in browse


def test_parse_release_groups_filters_non_studio() -> None:
    payload = {
        "release-groups": [
            {"id": "rg1", "title": "Operation: Doomsday", "primary-type": "Album",
             "secondary-types": [], "first-release-date": "1999-10-19"},
            {"id": "rg2", "title": "Live Bootleg", "primary-type": "Album",
             "secondary-types": ["Live"], "first-release-date": "2005"},
            {"id": "rg3", "title": "Greatest Hits", "primary-type": "Album",
             "secondary-types": ["Compilation"]},
            {"id": "rg4", "title": "Some Single", "primary-type": "Single",
             "secondary-types": []},
        ]
    }
    albums = parse_release_groups(payload, "art")
    assert [a.id for a in albums] == ["rg1"]      # only the studio album survives
    assert albums[0].year == 1999
    assert albums[0].kind == "album"
    assert albums[0].cover_url == "https://coverartarchive.org/release-group/rg1/front-500"


def test_parse_release_tracks_orders_across_media_and_reads_isrc() -> None:
    payload = {
        "media": [
            {"tracks": [
                {"position": 1, "recording": {"id": "r1", "title": "Intro", "length": 60000,
                                              "isrcs": ["USABC0000001"]}},
            ]},
            {"tracks": [
                {"position": 1, "recording": {"id": "r2", "title": "Track Two", "length": 120000}},
            ]},
        ]
    }
    tracks = parse_release_tracks(payload, "alb")
    assert [t.position for t in tracks] == [1, 2]   # global order across discs
    assert tracks[0].isrc == "USABC0000001"
    assert tracks[0].duration_ms == 60000
    assert tracks[1].isrc is None


def test_canonical_release_picks_earliest_then_lowest_id() -> None:
    payload = {"releases": [
        {"id": "b", "date": "2004-11-16", "status": "Official"},
        {"id": "a", "date": "2004-11-16", "status": "Official"},
        {"id": "z", "date": "2010", "status": "Official"},
    ]}
    assert canonical_release_id(payload) == "a"  # earliest date, tie broken by id
    assert canonical_release_id({"releases": []}) is None


def test_canonical_release_ignores_non_official_and_drops_bootleg_only_group() -> None:
    # An earlier bootleg must not be chosen over a later Official pressing.
    mixed = {"releases": [
        {"id": "boot", "date": "1999-01-01", "status": "Bootleg"},
        {"id": "off", "date": "2004-11-16", "status": "Official"},
    ]}
    assert canonical_release_id(mixed) == "off"
    # A group whose every release is unofficial drops out entirely.
    bootleg_only = {"releases": [{"id": "x", "date": "2000", "status": "Bootleg"}]}
    assert canonical_release_id(bootleg_only) is None
