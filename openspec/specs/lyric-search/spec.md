# lyric-search Specification

## Purpose
TBD - created by archiving change create-doomsday-foundation. Update Purpose after archive.
## Requirements
### Requirement: On-device hybrid semantic search
The system SHALL answer free-text queries over all lyric lines fully on-device: the
query is embedded by the bundled Core ML MiniLM encoder, scored by brute-force cosine
against precomputed line embeddings, and merged with FTS5 exact/prefix matches, with
exact matches ranked above semantic ones.

#### Scenario: Paraphrase finds the line
- **WHEN** the user searches a paraphrase of a known lyric (e.g. "living off borrowed time" phrased differently)
- **THEN** the matching line appears in the top results with its track, album, and line text

#### Scenario: Exact phrase pins to top
- **WHEN** the query is a verbatim substring of a lyric line
- **THEN** that line ranks above all semantic-only matches

#### Scenario: Fully offline
- **WHEN** the device has no network connectivity
- **THEN** search latency and results are unchanged

### Requirement: Results address playback time
Every search hit SHALL carry `(trackId, lineId, tStartMs?)`; hits from unsynced lyrics
carry a null timestamp and MUST render without a jump affordance.

#### Scenario: Synced hit is jumpable
- **WHEN** a hit's source line has `t_start_ms`
- **THEN** the result exposes a jump action carrying that timestamp

#### Scenario: Unsynced hit degrades gracefully
- **WHEN** a hit's source line has no timestamp
- **THEN** the result offers play-from-start and is visually marked unsynced

### Requirement: Search is a finite state machine
Search execution SHALL be modeled as sealed states (Idle, Encoding, Searching,
Results, Failed) with a pure reducer; no boolean loading flags.

#### Scenario: Encoder failure is a terminal state
- **WHEN** the Core ML encoder throws
- **THEN** the FSM transitions to Failed with a typed reason and the UI renders it explicitly

