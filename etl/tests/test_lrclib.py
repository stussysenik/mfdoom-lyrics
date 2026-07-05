from doomsday_etl import __version__
from doomsday_etl.lrclib import (
    choose_from_search,
    get_url,
    lyrics_for_track,
    search_url,
)


def test_scaffold_version() -> None:
    assert __version__ == "0.1.0"


def test_url_encoding_handles_spaces_and_specials() -> None:
    url = get_url("MF DOOM", "Rap Snitch Knishes", "Mm..Food", 132)
    assert "artist_name=MF+DOOM" in url
    assert "duration=132" in url
    assert "search?" in search_url("MF DOOM", "Doomsday")


def test_get_synced_preferred_and_parsed() -> None:
    payload = {
        "syncedLyrics": "[00:01.00]on doomsday\n[00:03.00]ever since",
        "plainLyrics": "on doomsday\never since",
        "duration": 200,
        "instrumental": False,
    }
    result = lyrics_for_track(payload, None, 200)
    assert result.synced and not result.instrumental
    assert [l.t_start_ms for l in result.lines] == [1000, 3000]
    assert result.lines[0].t_end_ms == 3000
    assert result.lines[1].t_end_ms == 200_000  # duration seconds → ms for the last line


def test_instrumental_flag_short_circuits() -> None:
    result = lyrics_for_track({"instrumental": True}, None, 180)
    assert result.instrumental and result.lines == ()


def test_plain_fallback_when_no_synced() -> None:
    result = lyrics_for_track({"plainLyrics": "line one\nline two"}, None, 120)
    assert not result.synced and len(result.lines) == 2
    assert all(l.t_start_ms is None for l in result.lines)


def test_search_fallback_prefers_synced_then_closest_duration() -> None:
    search = [
        {"plainLyrics": "x", "duration": 130},                     # plain, close
        {"syncedLyrics": "[00:02.00]y", "duration": 200},          # synced, far
        {"syncedLyrics": "[00:02.00]z", "duration": 132},          # synced, closest
    ]
    result = choose_from_search(search, target_duration_s=132)
    assert result.synced and result.lines[0].text == "z"


def test_get_empty_falls_through_to_search() -> None:
    result = lyrics_for_track({}, [{"plainLyrics": "hello", "duration": 100}], 100)
    assert result.lines[0].text == "hello"
