package com.doomsday.core.db

import app.cash.sqldelight.db.SqlDriver
import com.doomsday.core.TrackRef
import com.doomsday.core.search.SearchEngine

/**
 * Read-only view over the bundled doom.db (INV-3/INV-4). Catalog, lyrics, meta, and the
 * semantic search index are all served from here with zero network I/O. The [driver] is
 * opened read-only by the platform [openReadOnlyDriver] factory.
 */
class Dataset(private val driver: SqlDriver) {
    val db: DoomDatabase = DoomDatabase(driver)
    private val q get() = db.doomsdayQueries

    fun schemaVersion(): Int? = q.metaValue("schema_version").executeAsOneOrNull()?.toIntOrNull()
    fun datasetSha256(): String? = q.metaValue("dataset_sha256").executeAsOneOrNull()

    fun artists() = q.artists().executeAsList()
    fun albums(artistId: String) = q.albumsForArtist(artistId).executeAsList()
    fun tracks(albumId: String) = q.tracksForAlbum(albumId).executeAsList()

    /**
     * The play queue a lyric-jump enqueues: the hit's album from that track onward, as
     * vendor-neutral [TrackRef]s (playback spec — Jump enqueues context). Core owns this
     * hit→queue mapping so no adapter or view re-derives it from raw rows.
     */
    fun playQueueFrom(trackId: String): List<TrackRef> {
        val track = q.trackById(trackId).executeAsOneOrNull() ?: return emptyList()
        val album = q.albumById(track.album_id).executeAsOneOrNull()
        val artistName = album?.let { q.artistById(it.artist_id).executeAsOneOrNull()?.name }.orEmpty()
        return q.tracksForAlbum(track.album_id).executeAsList()
            .filter { it.position >= track.position }
            .map {
                TrackRef(
                    trackId = it.id,
                    title = it.title,
                    artistName = artistName,
                    isrc = it.isrc,
                    appleMusicId = it.apple_music_id,
                    localFile = it.local_file,
                )
            }
    }

    /** trackId → title, for labelling search hits without a per-hit round trip. */
    fun trackTitles(): Map<String, String> =
        q.allTrackTitles().executeAsList().associate { it.id to it.title }

    /**
     * Per-track audio analysis (musicology). Both are read-only projections over the deferred
     * stage-3 tables; either may be empty, which the telemetry view renders as an honest empty
     * state rather than fabricated curves (INV-3).
     */
    fun audioFeatures(trackId: String): Audio_features? =
        q.audioFeaturesForTrack(trackId).executeAsOneOrNull()

    fun featureFrames(trackId: String): List<FeatureFramesForTrack> =
        q.featureFramesForTrack(trackId).executeAsList()

    /** Build the in-memory hybrid search engine (loads every line vector once). */
    fun searchEngine(): SearchEngine = SearchEngine.build(db, driver)

    fun close() = driver.close()
}

/** Opens the bundled doom.db read-only. Platform actuals carry the read-only open flag (INV-4). */
expect fun openReadOnlyDriver(path: String): SqlDriver
