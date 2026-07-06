# library-browse Specification

## Purpose
TBD - created by archiving change create-doomsday-foundation. Update Purpose after archive.
## Requirements
### Requirement: Offline discography browsing
The app SHALL present the full persona → album → track hierarchy served exclusively
from the bundled read-only `doom.db`, with no network calls on the browse path except
artwork image loading.

#### Scenario: Cold offline launch
- **WHEN** the app launches with networking disabled
- **THEN** all nine personas, their albums (with year and title), and ordered track lists render fully, with artwork placeholders where images cannot load

#### Scenario: Dataset open is a state machine
- **WHEN** the bundled database is missing or fails integrity checks at launch
- **THEN** the UI renders an explicit failure state from the dataset-open FSM (never a blank screen or spinner without terminal states)

### Requirement: SwiftUI renders core state only
Browse views SHALL be pure functions of state emitted by the KMP core: no queries,
persistence, or business logic in the view layer.

#### Scenario: View-layer purity check
- **WHEN** the INV-5 lint (`rg -il "urlsession|sqlite|fts5" apps/ios/**/Views/`) runs
- **THEN** it returns zero hits

