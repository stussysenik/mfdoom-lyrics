from doomsday_etl.lrc import parse_lrc, parse_plain


def test_basic_centisecond_timestamps() -> None:
    lrc = "[00:01.50]first line\n[00:03.00]second line"
    lines = parse_lrc(lrc, duration_ms=5000)
    assert lines[0].t_start_ms == 1500 and lines[0].text == "first line"
    assert lines[0].t_end_ms == 3000            # end = next line start
    assert lines[1].t_start_ms == 3000
    assert lines[1].t_end_ms == 5000            # last line ends at track duration


def test_fraction_scaling_by_digit_count() -> None:
    # .5 = 500ms (tenths), .50 = 500ms (centis), .500 = 500ms (millis)
    assert parse_lrc("[00:00.5]a")[0].t_start_ms == 500
    assert parse_lrc("[00:00.50]a")[0].t_start_ms == 500
    assert parse_lrc("[00:00.500]a")[0].t_start_ms == 500
    assert parse_lrc("[00:00.05]a")[0].t_start_ms == 50
    assert parse_lrc("[00:00]a")[0].t_start_ms == 0


def test_minutes_beyond_59() -> None:
    assert parse_lrc("[75:30.00]long")[0].t_start_ms == (75 * 60 + 30) * 1000


def test_multi_timestamp_line_expands_and_sorts() -> None:
    # A repeated hook tagged at two times, declared once, out of order relative to a verse.
    lrc = "[00:10.00]verse\n[00:05.00][00:20.00]hook"
    lines = parse_lrc(lrc, duration_ms=30000)
    assert [(l.t_start_ms, l.text) for l in lines] == [
        (5000, "hook"),
        (10000, "verse"),
        (20000, "hook"),
    ]
    assert lines[-1].t_end_ms == 30000


def test_empty_marker_bounds_previous_line_then_dropped() -> None:
    # An empty tag marks where the sung line stops; it must not appear as a lyric.
    lrc = "[00:01.00]only line\n[00:04.00]"
    lines = parse_lrc(lrc, duration_ms=10000)
    assert len(lines) == 1
    assert lines[0].text == "only line"
    assert lines[0].t_end_ms == 4000  # bounded by the empty marker, not the duration


def test_metadata_tags_ignored() -> None:
    lrc = "[ar:MF DOOM]\n[ti:Doomsday]\n[offset:+250]\n[00:02.00]real line"
    lines = parse_lrc(lrc)
    assert len(lines) == 1
    assert lines[0].text == "real line"
    assert lines[0].line_index == 0


def test_word_level_tags_stripped_from_text() -> None:
    lines = parse_lrc("[00:01.00]<00:01.00>hey <00:01.50>you")
    assert lines[0].text == "hey you"


def test_repeated_identical_timestamps_zero_length() -> None:
    lines = parse_lrc("[00:05.00]a\n[00:05.00]b", duration_ms=9000)
    assert lines[0].t_start_ms == lines[0].t_end_ms == 5000  # zero-length but valid
    assert lines[1].t_start_ms == 5000 and lines[1].t_end_ms == 9000


def test_no_timestamps_returns_empty() -> None:
    assert parse_lrc("just some text\nno timing here") == []


def test_unknown_duration_leaves_last_end_none() -> None:
    lines = parse_lrc("[00:01.00]a")
    assert lines[0].t_end_ms is None


def test_plain_lyrics_have_no_timestamps() -> None:
    lines = parse_plain("line one\n\nline two\n")  # blank line skipped
    assert [l.text for l in lines] == ["line one", "line two"]
    assert all(l.t_start_ms is None and l.t_end_ms is None for l in lines)
    assert [l.line_index for l in lines] == [0, 1]
