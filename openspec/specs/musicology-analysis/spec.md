# musicology-analysis Specification

## Purpose
TBD - created by archiving change create-doomsday-foundation. Update Purpose after archive.
## Requirements
### Requirement: Telemetry is rendered, never computed
The app SHALL render musicology data (per-track BPM, key/scale, loudness, energy stats,
onset rate; per-track 1 Hz energy/continuity curves) exclusively from precomputed
`audio_features` and `feature_frame` rows; the app SHALL perform no runtime audio
analysis or DSP.

#### Scenario: Album telemetry view
- **WHEN** the user opens an album's telemetry view for an analyzed album
- **THEN** each track renders its feature strip and a tappable energy-over-time curve, with total render computation limited to scaling stored values

#### Scenario: Unanalyzed tracks degrade gracefully
- **WHEN** a track has no `audio_features` row (no matching local audio at ETL time)
- **THEN** the telemetry view marks it "not analyzed" without errors or layout collapse

### Requirement: Album energy-flow continuity
The telemetry view SHALL present an album-level energy-flow strip: per-track mean
energy in sequence, exposing the record's dynamic arc (rendered from stored
`energy_mean` values only).

#### Scenario: Madvillainy arc
- **WHEN** the user opens Madvillainy's telemetry with analysis data present
- **THEN** a sequential energy strip across all tracks renders, ordered by track position

