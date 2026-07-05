package com.doomsday.core.db

import app.cash.sqldelight.db.SqlDriver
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

    /** Build the in-memory hybrid search engine (loads every line vector once). */
    fun searchEngine(): SearchEngine = SearchEngine.build(db, driver)

    fun close() = driver.close()
}

/** Opens the bundled doom.db read-only. Platform actuals carry the read-only open flag (INV-4). */
expect fun openReadOnlyDriver(path: String): SqlDriver
