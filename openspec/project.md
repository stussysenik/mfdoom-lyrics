# DOOMSDAY — Project Doctrine

Timeless document. Every statement here is an invariant of the *current state* of the
repo, phrased so it can be checked mechanically ("the linter"). If the repo and this
document disagree, the repo is wrong or this document must be amended in the same PR —
never silently.

## Purpose

An iOS app (codename **Doomsday**) for the complete MF DOOM extended discography:
browse, play, and study. Headline capability: **semantic search over all lyrics that
jumps playback to the exact timestamp of the matched line.** Secondary: precomputed
musicology analysis (energy flow, continuity) rendered as visualization.

## Architecture — the Onion

```
┌───────────────────────────────────────────────┐
│ apps/ios      SwiftUI shell + vendor adapters │  outer: replaceable
│ ┌───────────────────────────────────────────┐ │
│ │ core        KMP: domain, search, FSMs,    │ │  middle: pure, portable
│ │             ports (interfaces only)       │ │
│ │ ┌───────────────────────────────────────┐ │ │
│ │ │ doom.db   preloaded SQLite dataset    │ │ │  kernel: static, versioned
│ │ │           built by etl/ (Python)      │ │ │
│ │ └───────────────────────────────────────┘ │ │
│ └───────────────────────────────────────────┘ │
└───────────────────────────────────────────────┘
```

Repo layout:

```
etl/        Python (uv) build-time pipeline → dist/doom.db + dist/manifest.json
core/       Kotlin Multiplatform shared module (iosArm64, iosSimulatorArm64, jvm for tests)
apps/ios/   Xcode project: SwiftUI app, embeds core framework + doom.db + query-encoder model
openspec/   this
```

## Invariants (the linter)

Each invariant has an **Assert** (what must be true) and a **Check** (how to verify).
Run all checks before claiming any milestone complete.

### INV-1 — Vendor isolation
**Assert:** `core/` contains no vendor SDK reference. Playback vendors exist only as
adapters in `apps/ios/`.
**Check:** `rg -il "musickit|deezer|soundcloud|spotify|avfoundation" core/ --glob '!*.md'` → zero hits.

### INV-2 — Playback is a port
**Assert:** All playback flows through the `PlaybackPort` interface defined in `core/`.
Vendor player APIs appear only inside `apps/ios/**/Adapters/`.
**Check:** `rg -l "ApplicationMusicPlayer|AVPlayer|AVAudioPlayer" apps/ios --glob '!**/Adapters/*'` → zero hits, and ≥2 classes match `rg -l "PlaybackPort" apps/ios/**/Adapters/`.

### INV-3 — Offline kernel
**Assert:** Catalog, lyrics, search, and analysis are served entirely from the bundled
`doom.db`. `core/` performs no network I/O. The app performs no network calls except
inside adapters (playback/artwork streaming).
**Check:** `rg -il "ktor|httpclient|urlsession|okhttp" core/ --glob '!*.md'` → zero hits.

### INV-4 — Preloaded, read-only dataset
**Assert:** `doom.db` is produced only by `etl/`, ships in the app bundle, and is opened
read-only at runtime. The app never mutates it; user state (queue, prefs) lives elsewhere.
**Check:** `rg -n "readOnly\s*=\s*true|SQLITE_OPEN_READONLY|immutable=1" core/ apps/ios` → ≥1 hit at the dataset-open site; `rg -n "INSERT|UPDATE|DELETE" core/src` scoped to doom.db access → zero hits.

### INV-5 — UI = f(state)
**Assert:** SwiftUI views render state emitted by `core/` and dispatch intents; they
contain no business logic, persistence, or networking.
**Check:** `rg -il "urlsession|sqlite|fts5" apps/ios/**/Views/` → zero hits. Review rule: a view body may branch only on state enums it receives.

### INV-6 — Explicit finite state machines
**Assert:** Every async flow (dataset open, search, playback, adapter auth) is modeled
as a sealed Kotlin state hierarchy with a pure reducer — XState semantics. No paired
boolean flags (`isLoading` + `isError`) anywhere. Retries are typed policies
(max attempts, exponential backoff), never inline loops.
**Check:** `rg -n "isLoading|isError|isFetching" core/ apps/ios` → zero hits; `rg -n "sealed (interface|class) .*(State|Phase)" core/src` → ≥3 hits; `rg -n "RetryPolicy" core/src etl/` → ≥1 definition per layer.

### INV-7 — Deterministic ETL
**Assert:** `etl/` is idempotent and deterministic: rerunning against the same cached
inputs reproduces a byte-identical `doom.db` content hash in `manifest.json`. All
fetches are cached to disk; all network stages carry a `RetryPolicy` and honor
MusicBrainz's 1 req/s + User-Agent rules.
**Check:** run pack twice → `dataset_sha256` identical; `rg -n "User-Agent" etl/` → present.

### INV-8 — Binary truth
**Assert:** No milestone or task is claimed complete without these passing:
- `cd etl && uv run pytest`
- `./gradlew :core:check` (jvm target runs unit tests)
- `xcodebuild test -project apps/ios/Doomsday.xcodeproj -scheme Doomsday -destination 'platform=iOS Simulator,name=iPhone 16'`
**Check:** the commands above, exit code 0. "It compiles" is not "it works."

### INV-9 — Data provenance
**Assert:** Shipped data derives only from: MusicBrainz (metadata), LRCLIB (lyrics),
and analysis of locally-owned audio files (derived features only — raw audio is never
committed nor bundled). No Genius scraping. No audio redistribution.
**Check:** `rg -il "genius" etl/ core/ apps/ios --glob '!*.md'` → zero hits; `git ls-files | rg -i "\.(mp3|m4a|flac|wav)$"` → zero hits.

### INV-10 — Surgical diffs
**Assert:** Changes land as small verifiable batches (<100 LOC target); no drive-by
refactors; abstractions grow at boundaries (new adapter, new ETL stage, new column),
never by widening existing functions with flags.
**Check:** review rule; a function gaining a boolean parameter is a violation (extract
instead, per SRP).

## Conventions

- Kotlin: immutable data classes, `StateFlow` for state exposure, no mutable singletons.
- Swift: SwiftUI only, adapters conform to Kotlin ports via the generated framework.
- Python: `uv` project, typed (`mypy --strict` clean), each ETL stage a pure function
  `cache → cache` with an explicit manifest.
- SQLite: schema versioned in `etl/schema.sql`; `core/` reads via SQLDelight against
  the same schema file.
- Apple builds/tests are driven through **FlowDeck** (`flowdeck build` / `flowdeck test`
  / `flowdeck logs`) when available — the `xcodebuild` commands in INV-8 define the
  *contract*; FlowDeck is the preferred driver that fulfills it.
- One OpenSpec change at a time; archive on deploy; this document is amended only with
  evidence (a check that proves the new assertion).
