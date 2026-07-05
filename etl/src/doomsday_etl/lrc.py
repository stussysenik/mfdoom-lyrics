"""LRC (synced-lyrics) parsing — the timing kernel behind lyric-jump.

Correctness is the product here: a wrong timestamp sends playback to the wrong bar. The
parser is a pure function `text -> [LyricLine]` with an explicit model of every LRC quirk
LRCLIB emits in the wild.

Timing model
------------
1. Each source line may carry several timestamp tags (`[00:01.00][00:59.30] hook`), a
   repeated-chorus convention: one event per tag, all sharing the line's text.
2. Fractions are position-scaled: `.xx` = centiseconds (×10 ms), `.xxx` = milliseconds,
   `.x` = tenths (×100 ms). Minutes may exceed 59.
3. Events are sorted by start time (repeated choruses arrive out of order). Each event's
   end = the next event's start; the final event ends at the track duration (or None).
4. Empty-text tags are kept ONLY as timing boundaries — they correctly end the previous
   sung line — then dropped from the emitted lines. Word-level `<mm:ss.xx>` tags are
   stripped from text. `[ar:]`/`[ti:]`/`[offset:]` metadata carry no timestamp and so
   never produce an event. (LRCLIB synced lyrics do not use `offset`; we do not guess a
   sign for it.)
"""

from __future__ import annotations

import re

from .model import LyricLine

# [mm:ss], [mm:ss.xx], [mm:ss.xxx]  — fraction separator may be '.' or ':'.
_TIMESTAMP = re.compile(r"\[(\d+):([0-5]?\d)(?:[.:](\d{1,3}))?\]")
# Enhanced-LRC word-level timings inside the text, e.g. "<00:12.34> word".
_WORD_TAG = re.compile(r"<\d+:\d{1,2}(?:[.:]\d{1,3})?>")


def _tag_to_ms(minutes: str, seconds: str, frac: str | None) -> int:
    total = (int(minutes) * 60 + int(seconds)) * 1000
    if frac:
        total += int(frac) * 10 ** (3 - len(frac))  # scale by digit count
    return total


def parse_lrc(text: str, duration_ms: int | None = None) -> list[LyricLine]:
    """Parse synced LRC into ordered, timestamped lines. Empty result if nothing is timed."""
    events: list[tuple[int, str]] = []  # (t_start_ms, text)
    for raw in text.splitlines():
        stamps = list(_TIMESTAMP.finditer(raw))
        if not stamps:
            continue  # metadata tag or stray line — not a timed lyric
        body = _TIMESTAMP.sub("", raw)
        body = _WORD_TAG.sub("", body).strip()
        for m in stamps:
            events.append((_tag_to_ms(m.group(1), m.group(2), m.group(3)), body))

    if not events:
        return []

    # Stable sort by start time: repeated-chorus tags interleave out of order.
    events.sort(key=lambda e: e[0])

    lines: list[LyricLine] = []
    index = 0
    for i, (t_start, body) in enumerate(events):
        # End boundary uses the NEXT event even if that event is an empty marker,
        # so a sung line ends exactly where the next tag begins.
        t_end = events[i + 1][0] if i + 1 < len(events) else duration_ms
        if not body:
            continue  # empty marker: it served its boundary role, now drop it
        lines.append(LyricLine(line_index=index, text=body, t_start_ms=t_start, t_end_ms=t_end))
        index += 1
    return lines


def parse_plain(text: str) -> list[LyricLine]:
    """Plain (unsynced) lyrics → searchable lines with no timestamps (jump disabled)."""
    lines: list[LyricLine] = []
    index = 0
    for raw in text.splitlines():
        body = raw.strip()
        if not body:
            continue
        lines.append(LyricLine(line_index=index, text=body, t_start_ms=None, t_end_ms=None))
        index += 1
    return lines
