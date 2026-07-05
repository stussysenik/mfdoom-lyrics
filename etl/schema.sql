-- Doomsday dataset schema (schema_version = 1).
-- Single source of truth for the shape of doom.db. The ETL packer builds against this;
-- core/ reads against this via SQLDelight. Amend only with an accompanying invariant check.

CREATE TABLE artist(
    id         TEXT PRIMARY KEY,        -- MusicBrainz artist MBID
    name       TEXT NOT NULL,
    sort_order INTEGER NOT NULL,        -- stable display order (persona roster)
    has_lyrics INTEGER NOT NULL         -- 0/1; Metal Fingers = 0 (instrumental)
);

CREATE TABLE album(
    id        TEXT PRIMARY KEY,         -- release-group MBID
    artist_id TEXT NOT NULL REFERENCES artist(id),
    title     TEXT NOT NULL,
    year      INTEGER,
    cover_url TEXT,
    kind      TEXT NOT NULL             -- 'album' | 'ep'
);

CREATE TABLE track(
    id            TEXT PRIMARY KEY,     -- recording MBID
    album_id      TEXT NOT NULL REFERENCES album(id),
    title         TEXT NOT NULL,
    position      INTEGER NOT NULL,     -- 1-based track number within album
    duration_ms   INTEGER,
    isrc          TEXT,                 -- for MusicKit catalog resolution
    apple_music_id TEXT,
    local_file    TEXT                  -- basename in AUDIO_DIR, if analyzed
);

CREATE TABLE lyric_line(
    id         INTEGER PRIMARY KEY,     -- rowid; referenced by fts + embedding
    track_id   TEXT NOT NULL REFERENCES track(id),
    line_index INTEGER NOT NULL,        -- 0-based order within track
    t_start_ms INTEGER,                 -- NULL when only plain (unsynced) lyrics exist
    t_end_ms   INTEGER,                 -- NULL likewise; else next line's start / track end
    text       TEXT NOT NULL
);

-- Exact / prefix search. External-content FTS mirrors lyric_line.text by rowid.
CREATE VIRTUAL TABLE lyric_fts USING fts5(text, content=lyric_line, content_rowid=id);

CREATE TABLE line_embedding(
    line_id INTEGER PRIMARY KEY REFERENCES lyric_line(id),
    vec     BLOB NOT NULL              -- 384 × float32, little-endian, L2-normalized (1536 bytes)
);

CREATE TABLE audio_features(
    track_id              TEXT PRIMARY KEY REFERENCES track(id),
    bpm                   REAL,
    key                   TEXT,
    scale                 TEXT,
    loudness_lufs         REAL,
    energy_mean           REAL,
    energy_std            REAL,
    onset_rate            REAL,
    spectral_centroid_mean REAL
);

CREATE TABLE feature_frame(
    track_id          TEXT NOT NULL REFERENCES track(id),
    t_ms              INTEGER NOT NULL,
    energy            REAL NOT NULL,
    spectral_centroid REAL,
    PRIMARY KEY(track_id, t_ms)         -- 1 Hz curves
);

CREATE TABLE meta(
    key   TEXT PRIMARY KEY,
    value TEXT NOT NULL                 -- schema_version, dataset_sha256, counts.*, coverage.*
);

-- Read-path indices (kept minimal; brute-force cosine needs no vector index).
CREATE INDEX idx_album_artist ON album(artist_id, year);
CREATE INDEX idx_track_album  ON track(album_id, position);
CREATE INDEX idx_line_track   ON lyric_line(track_id, line_index);
CREATE INDEX idx_frame_track  ON feature_frame(track_id, t_ms);
