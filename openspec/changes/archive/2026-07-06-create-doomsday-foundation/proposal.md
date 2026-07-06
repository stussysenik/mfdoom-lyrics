# Create Doomsday Foundation

## Why

There is no app. The goal: the fastest, minimal-essentialist iOS app for the complete
MF DOOM extended discography, whose headline feature — semantic lyric search that jumps
playback to the exact timestamp of the matched line — is only possible because research
confirmed **LRCLIB serves free, time-synced (LRC) lyrics for the DOOM catalog**
(sampled 7/7 across MF DOOM, Viktor Vaughn, King Geedorah, Danger Doom, KMD, JJ DOOM),
eliminating the originally-planned Genius scraping (ToS-violating, and timestamp-less).
[Corrected 2026-07-05 at G2: the full-catalog fetch showed synced coverage tops out
~66%, not "full" — the sample was popular-track-biased. Plain lyrics stay searchable;
the synced gate was set to the real 60% floor. See design.md pack stage.]

Everything expensive (lyric fetching, embedding, audio DSP/musicology analysis) moves
to a build-time ETL; the app ships a preloaded read-only SQLite kernel and stays
instant and offline. Playback vendors (local files first, then MusicKit; Deezer/
SoundCloud later) plug into a seek-capable port — built once, forever.

## What Changes

- **New capability `dataset-etl`** — Python pipeline: MusicBrainz discography (9 fixed
  persona artist IDs) → LRCLIB synced lyrics → Essentia analysis of locally-owned audio
  → MiniLM line embeddings → deterministic `doom.db` + `manifest.json` + exported
  Core ML query encoder.
- **New capability `library-browse`** — KMP core + SwiftUI: personas → albums → tracks
  with artwork, served entirely from `doom.db`.
- **New capability `lyric-search`** — hybrid semantic (on-device query embedding +
  brute-force cosine over precomputed line vectors) + FTS5 exact search, results
  addressed to `(track, line, t_start_ms)`.
- **New capability `playback`** — `PlaybackPort` (play/pause/seek/state) in core;
  `LocalFilePlaybackAdapter` and `MusicKitPlaybackAdapter` in the iOS layer; queue;
  **lyric-jump**: tapping a search result loads the track and seeks to the line's
  timestamp.
- **New capability `musicology-analysis`** — precomputed per-track features and 1 Hz
  energy/continuity curves rendered as album "telemetry" visualizations. No runtime DSP
  (impossible on DRM streams — vendor-blocked, not a choice).
- **New `openspec/project.md`** — the timeless doctrine: 10 mechanically-checkable
  invariants that lint the current state of the repo.

## Capability Dependency Order

`dataset-etl` → `library-browse` → `lyric-search` → `playback` (lyric-jump closes the
loop) → `musicology-analysis`. One long-horizon task walks this spine with binary-truth
gates (see `tasks.md`).

## Impact

- Affected specs: all five are new (greenfield).
- Affected code: new `etl/`, `core/`, `apps/ios/` trees.
- Constraints accepted: MusicKit playback requires an Apple Music subscription; local
  audio files are required for full-track analysis and are never committed or shipped;
  MusicBrainz rate limit is 1 req/s with a mandatory User-Agent.
