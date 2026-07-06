# playback Specification

## Purpose
TBD - created by archiving change create-doomsday-foundation. Update Purpose after archive.
## Requirements
### Requirement: Seek-capable playback port
The KMP core SHALL define a vendor-neutral `PlaybackPort` (load, play, pause,
seek(positionMs), observable sealed PlaybackState) and SHALL contain no vendor SDK
references; all vendor code lives in iOS-layer adapters.

#### Scenario: Vendor isolation lint
- **WHEN** the INV-1 lint (`rg -il "musickit|deezer|soundcloud|spotify|avfoundation" core/ --glob '!*.md'`) runs
- **THEN** it returns zero hits

#### Scenario: Two adapters prove the contract
- **WHEN** the change is complete
- **THEN** both `LocalFilePlaybackAdapter` (AVFoundation, user-supplied files) and `MusicKitPlaybackAdapter` (ApplicationMusicPlayer) conform to `PlaybackPort`

### Requirement: Lyric-jump playback
Activating a synced search hit SHALL load its track on the active adapter and, once
playing, seek to the line's `t_start_ms` minus 300 ms padding, landing within ±1500 ms.

#### Scenario: End-to-end jump (the headline, CI-verifiable)
- **WHEN** a UI test searches a known line against a bundled fixture audio file and taps the top hit
- **THEN** PlaybackState reaches Playing with positionMs within ±1500 ms of the line's t_start_ms, using the local-file adapter with no accounts or network

#### Scenario: Unresolvable track fails explicitly
- **WHEN** the active adapter cannot resolve the track (e.g. not in Apple Music catalog, no local file)
- **THEN** PlaybackState becomes Failed with a typed reason surfaced in the UI; no silent adapter fallback

### Requirement: Queue as immutable state
The play queue SHALL be an immutable list plus index owned by the core playback FSM;
user state persists outside the read-only dataset.

#### Scenario: Jump enqueues context
- **WHEN** a lyric-jump starts playback from a search hit
- **THEN** the queue becomes the hit's album from that track onward, and next/previous behave accordingly

### Requirement: MusicKit adapter resolves by identity
The MusicKit adapter SHALL resolve tracks ISRC-first, falling back to
artist+title+duration search, and SHALL model authorization/subscription as FSM states.

#### Scenario: Unauthorized session
- **WHEN** the user has not granted MusicKit authorization or lacks a subscription
- **THEN** the adapter reports a distinct state the UI renders with a recovery action, and the local-file adapter remains selectable

