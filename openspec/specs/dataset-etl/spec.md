# dataset-etl Specification

## Purpose
TBD - created by archiving change create-doomsday-foundation. Update Purpose after archive.
## Requirements
### Requirement: Deterministic preloaded dataset build
The system SHALL provide a Python ETL pipeline that builds `dist/doom.db` and
`dist/manifest.json` from MusicBrainz metadata, LRCLIB lyrics, and analysis of
locally-owned audio, such that reruns over the same cached inputs produce an identical
`dataset_sha256`.

#### Scenario: Rerun is byte-stable
- **WHEN** the pack stage runs twice over an unchanged cache
- **THEN** `manifest.json.dataset_sha256` is identical across both runs

#### Scenario: Network stages are resilient and polite
- **WHEN** MusicBrainz or LRCLIB responds with 429, a 5xx, or a timeout
- **THEN** the stage retries under a typed RetryPolicy (max 5 attempts, exponential backoff capped at 60s) while never exceeding 1 request/second to MusicBrainz with a descriptive User-Agent

### Requirement: Full persona discography
The ETL SHALL ingest official studio albums and EPs for exactly the nine fixed
MusicBrainz artist IDs listed in the change's `design.md`, treating Metal Fingers as
instrumental (no lyric rows).

#### Scenario: Canonical albums present
- **WHEN** the discography stage completes
- **THEN** the dataset contains at least Operation: Doomsday, Mm..Food, Madvillainy, The Mouse and the Mask, Vaudeville Villain, Take Me to Your Leader, and Key to the Kuffs, each with ordered tracks and durations

### Requirement: Synced lyrics with coverage gate
The ETL SHALL fetch lyrics from LRCLIB (exact `get` with duration, `search` fallback),
parse LRC timestamps into per-line `t_start_ms`/`t_end_ms`, and SHALL fail the build if
lyric coverage is below 90% or synced coverage below 80% of lyric-bearing tracks.

#### Scenario: Synced line has playable address
- **WHEN** a track has `syncedLyrics` in LRCLIB
- **THEN** every parsed line row stores `t_start_ms`, and `t_end_ms` equals the next line's start (track duration for the last line)

#### Scenario: Coverage regression fails loudly
- **WHEN** the pack stage computes coverage below either threshold
- **THEN** the build exits non-zero and prints the per-album misses

### Requirement: Precomputed musicology features
The ETL SHALL analyze audio files found in `AUDIO_DIR` (matched to tracks by tags or
fuzzy title), producing per-track features (BPM, key/scale, integrated LUFS, energy
stats, onset rate, spectral centroid) and 1 Hz energy/centroid frames; raw audio SHALL
never be committed or bundled.

#### Scenario: Derived data only
- **WHEN** the analysis stage completes
- **THEN** `doom.db` contains `audio_features` and `feature_frame` rows for matched tracks and the git tree contains no audio files

### Requirement: Line embeddings and query encoder parity
The ETL SHALL embed every lyric line with all-MiniLM-L6-v2 (384-dim, L2-normalized,
little-endian float32 BLOBs) and export the same model as a Core ML package whose
outputs match sentence-transformers with cosine ≥ 0.999 on a fixed probe set.

#### Scenario: Encoder parity gate
- **WHEN** the export-encoder stage runs
- **THEN** it asserts cosine similarity ≥ 0.999 between Core ML and reference embeddings for every probe sentence, failing the build otherwise

