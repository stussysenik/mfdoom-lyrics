# Design — Doomsday Foundation

Self-contained: an executor with zero conversation context must be able to build from
this document plus the spec deltas. All external facts below were verified live on
2026-07-05.

## Context

- Greenfield repo. Target: iOS 17+ (SwiftUI), Kotlin Multiplatform core, Python ETL.
- Executing agent must obey `openspec/project.md` invariants INV-1..INV-10 at every step.

## Verified External Facts

### MusicBrainz (discography source — free, open)

- Endpoint: `https://musicbrainz.org/ws/2/` (JSON via `fmt=json`).
- **Rules: max 1 request/second, mandatory descriptive `User-Agent`** (e.g.
  `doomsday-etl/0.1 (contact email)`). Violations get throttled/banned.
- Release groups per artist:
  `GET /ws/2/release-group?artist=<MBID>&type=album|ep&fmt=json&limit=100`
- Recordings per release: browse `release` with `inc=recordings+media`.
- **Persona roster (fixed input, MBIDs verified):**

| Persona | MusicBrainz Artist ID | Lyrics? |
|---|---|---|
| MF DOOM | `188711ed-c99b-439c-844a-ca831f63a727` | yes |
| Madvillain | `4e024037-14b7-4aea-99ad-c6ace63b9620` | yes |
| Viktor Vaughn | `2aa5bd46-43ba-4a09-9c7e-20b07036db51` | yes |
| King Geedorah | `343ce4fa-54b3-47b8-bd27-b379cf50f7ff` | yes |
| DANGERDOOM | `be0cb2f2-71c3-4e95-a584-c19248951ff4` | yes |
| KMD | `543edda0-d61e-4698-97fa-1f34a1322d20` | yes |
| JJ DOOM | `edc0f73d-6290-4d11-ae34-6b447f850162` | yes |
| NehruvianDOOM | `d37ba334-7141-4a16-9e27-4c511143ac72` | yes |
| Metal Fingers | `2a827687-f114-46fe-9e5d-74acb7d33995` | instrumental — browse/play only |

- Cover art: `https://coverartarchive.org/release-group/<MBID>/front-500` (no auth).

### LRCLIB (lyrics source — free, no auth, no key)

- Search: `GET https://lrclib.net/api/search?artist_name=..&track_name=..&album_name=..`
- Best match: `GET https://lrclib.net/api/get?artist_name=..&track_name=..&album_name=..&duration=<sec>`
- Response fields: `plainLyrics` (string), `syncedLyrics` (LRC text: `[mm:ss.xx] line`),
  `instrumental` (bool), `duration`.
- Verified coverage: synced lyrics present for sampled tracks across all lyric-bearing
  personas (7/7).
- LRC parsing: line timestamp = start; end = next line's start (last line ends at track
  duration). Repeated-timestamp and multi-timestamp-per-line forms must be handled.

### Hard vendor constraints (drive the architecture)

- No third-party API provides raw PCM of catalog streams → **runtime DSP is impossible**;
  analysis must be ETL-time over locally-owned files.
- Deezer API: 30s previews only → metadata/preview enrichment tier, never the player.
- Spotify audio-features API: dead for new apps (Nov 2024). Not a dependency.
- MusicKit: full-catalog playback + precise seek, requires user's Apple Music
  subscription; catalog track matching via `MusicCatalogSearchRequest` (ISRC when
  available in MusicBrainz data, else artist+title+duration heuristic).

## Dataset Schema (`etl/schema.sql`, read by core via SQLDelight)

```sql
CREATE TABLE artist(id TEXT PRIMARY KEY, name TEXT NOT NULL, sort_order INTEGER NOT NULL,
                    has_lyrics INTEGER NOT NULL);
CREATE TABLE album(id TEXT PRIMARY KEY, artist_id TEXT NOT NULL REFERENCES artist(id),
                   title TEXT NOT NULL, year INTEGER, cover_url TEXT, kind TEXT NOT NULL);
CREATE TABLE track(id TEXT PRIMARY KEY, album_id TEXT NOT NULL REFERENCES album(id),
                   title TEXT NOT NULL, position INTEGER NOT NULL, duration_ms INTEGER,
                   isrc TEXT, apple_music_id TEXT, local_file TEXT);
CREATE TABLE lyric_line(id INTEGER PRIMARY KEY, track_id TEXT NOT NULL REFERENCES track(id),
                        line_index INTEGER NOT NULL, t_start_ms INTEGER, t_end_ms INTEGER,
                        text TEXT NOT NULL);          -- t_* NULL when only plain lyrics exist
CREATE VIRTUAL TABLE lyric_fts USING fts5(text, content=lyric_line, content_rowid=id);
CREATE TABLE line_embedding(line_id INTEGER PRIMARY KEY REFERENCES lyric_line(id),
                            vec BLOB NOT NULL);       -- 384 float32, little-endian
CREATE TABLE audio_features(track_id TEXT PRIMARY KEY REFERENCES track(id),
                            bpm REAL, key TEXT, scale TEXT, loudness_lufs REAL,
                            energy_mean REAL, energy_std REAL, onset_rate REAL,
                            spectral_centroid_mean REAL);
CREATE TABLE feature_frame(track_id TEXT NOT NULL REFERENCES track(id), t_ms INTEGER NOT NULL,
                           energy REAL NOT NULL, spectral_centroid REAL,
                           PRIMARY KEY(track_id, t_ms));  -- 1 Hz curves
CREATE TABLE meta(key TEXT PRIMARY KEY, value TEXT NOT NULL);
-- meta rows: schema_version, dataset_sha256, built_from_cache_sha256, counts.*
```

## ETL (`etl/`, Python, uv)

Stages are pure functions over an on-disk cache (`etl/cache/`), each idempotent,
each wrapped in `RetryPolicy(max_attempts=5, backoff=exponential(base=1s, cap=60s),
retry_on=[429, 5xx, timeout])`:

1. **discography** — fetch release-groups + recordings for the 9 MBIDs; official
   studio albums/EPs only (skip bootlegs/compilations by `secondary-types`); dedupe
   release-group to one canonical release.
2. **lyrics** — LRCLIB `get` (with duration) then `search` fallback per track; store
   raw JSON in cache; parse LRC → `lyric_line` rows.
3. **analysis** — scan `AUDIO_DIR` (env var; user-supplied, never committed);
   match files to tracks by tag/fuzzy-title; run Essentia (librosa fallback):
   BPM, key/scale, integrated LUFS, RMS-energy stats, onset rate, spectral centroid,
   plus 1 Hz energy/centroid frames.
4. **embed** — `sentence-transformers all-MiniLM-L6-v2` (384-dim) per lyric line,
   L2-normalized, serialized little-endian float32.
5. **pack** — build `dist/doom.db` from cache deterministically (stable ordering,
   fixed page size, no timestamps) + `dist/manifest.json` (counts, coverage %,
   `dataset_sha256`). Fails if lyric coverage < 90% or synced coverage < 60% of
   lyric-bearing tracks (denominator excludes LRCLIB-confirmed instrumentals). The
   synced floor is 60%, not 80%: the full-catalog live fetch showed LRCLIB tops out
   ~66% synced for this underground catalog — the 80% assumption held only for the
   popular-track sample. Unsynced lines stay searchable; only jump-to-timestamp needs
   a synced line.
6. **export-encoder** — convert the same MiniLM to `dist/QueryEncoder.mlpackage`
   (coremltools) + bundle the WordPiece `vocab.txt`. ETL asserts parity: Core ML
   output vs sentence-transformers output cosine ≥ 0.999 on a fixed probe set.

## Core (`core/`, KMP: iosArm64 + iosSimulatorArm64 + jvm-for-tests)

- **Data**: SQLDelight over `schema.sql`; DB opened read-only (INV-4).
- **Search**: `SearchEngine.search(queryText, queryVec: FloatArray?) → List<LyricHit>`
  where `LyricHit = (trackId, lineId, text, tStartMs, score)`. Hybrid: cosine over all
  `line_embedding` vecs (loaded once into a flat `FloatArray`; ~30k lines × 384 dims
  is brute-force in <10 ms — no ANN index, no sqlite-vec native extension; recorded
  tradeoff: simplicity + portability over premature indexing) merged with FTS5
  exact/prefix hits (exact matches pinned above semantic ones).
- **Ports** (interfaces only, INV-1/INV-2):

```kotlin
interface PlaybackPort {
    suspend fun load(track: TrackRef): LoadResult
    fun play(); fun pause()
    suspend fun seek(positionMs: Long)
    val state: StateFlow<PlaybackState>
}
sealed interface PlaybackState {
    data object Idle : PlaybackState
    data class Loading(val track: TrackRef) : PlaybackState
    data class Playing(val track: TrackRef, val positionMs: Long) : PlaybackState
    data class Paused(val track: TrackRef, val positionMs: Long) : PlaybackState
    data class Failed(val track: TrackRef?, val reason: PlaybackError) : PlaybackState
}
interface QueryEncoderPort { suspend fun encode(text: String): FloatArray } // 384-dim
```

- **FSMs** (INV-6): sealed states + pure `reduce(state, event) → state` for dataset-open,
  search, playback session, and adapter auth. `RetryPolicy` type shared by core and
  mirrored in ETL. Queue = immutable list + index, persisted in app-side storage
  (never in doom.db).

## iOS (`apps/ios/`, SwiftUI)

- Embeds: core XCFramework, `doom.db`, `QueryEncoder.mlpackage`, `vocab.txt`.
- **Adapters** (`apps/ios/Doomsday/Adapters/`):
  - `LocalFilePlaybackAdapter` — AVFoundation over files in the app's Documents dir
    (user copies audio in via Files/Finder); proves the port, powers UI tests.
  - `MusicKitPlaybackAdapter` — `ApplicationMusicPlayer`; catalog resolution by
    ISRC → fallback search; auth modeled as an FSM state, not a boolean.
  - `CoreMLQueryEncoder : QueryEncoderPort` — WordPiece tokenize → MiniLM → mean-pool
    → normalize.
- **Lyric-jump flow**: search field → `QueryEncoderPort.encode` → `SearchEngine.search`
  → results list → tap → `PlaybackPort.load(track)`; on `Playing`, `seek(tStartMs)`.
  If the active adapter can't resolve the track, surface `Failed(reason)` — never
  silent fallback.
- **Analysis UI**: album "telemetry" view — per-track feature strip + tappable 1 Hz
  energy curve (pure rendering of `feature_frame`; zero computation beyond scaling).

## Decisions & Rejected Alternatives

| Decision | Rejected | Why |
|---|---|---|
| LRCLIB + MusicBrainz derived dataset | Genius scraping | ToS violation, fragile HTML, and **no timestamps** — the headline feature dies without synced lines |
| ETL-time analysis of owned audio | runtime DSP | vendors never expose PCM; Spotify features API is dead |
| Brute-force cosine in core | sqlite-vec / ANN | catalog is ~30k lines; native extension on iOS adds risk for zero perceptible gain |
| Bundled MiniLM Core ML encoder | server-side embedding | app must be offline-instant (INV-3); 384-dim MiniLM ≈ 23 MB, acceptable |
| Local-file adapter first | MusicKit first | CI-verifiable without subscription/account; proves the port before vendor quirks |
| Sealed-state FSMs hand-rolled | XState port / library dep | XState semantics wanted, JS dependency not; ~100 LOC of sealed types suffices |

## Risks

- **LRCLIB gaps/mismatched timestamps** on deep cuts → coverage gate in pack stage
  surfaces this as a report, not a silent miss; unsynced lines still searchable
  (jump disabled when `t_start_ms IS NULL`).
- **MusicKit catalog mismatch** (remasters/regional variants) → ISRC-first matching;
  mismatches land in `Failed(TrackNotInCatalog)` with the local-file adapter as the
  user-visible alternative.
- **Timestamp drift between LRCLIB sync and streaming master** → acceptable ±1–2 s for
  v1; seek lands at line start minus 300 ms padding.
