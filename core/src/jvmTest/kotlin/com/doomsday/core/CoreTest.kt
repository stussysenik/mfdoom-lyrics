package com.doomsday.core

import app.cash.sqldelight.driver.jdbc.sqlite.JdbcSqliteDriver
import com.doomsday.core.db.Dataset
import com.doomsday.core.db.DoomDatabase
import com.doomsday.core.ports.PlaybackState
import com.doomsday.core.search.EMBEDDING_DIMS
import com.doomsday.core.state.AuthEvent
import com.doomsday.core.state.AuthState
import com.doomsday.core.state.DatasetError
import com.doomsday.core.state.DatasetEvent
import com.doomsday.core.state.DatasetState
import com.doomsday.core.state.Playback
import com.doomsday.core.state.PlaybackEvent
import com.doomsday.core.state.PlaybackSession
import com.doomsday.core.state.SearchError
import com.doomsday.core.state.SearchEvent
import com.doomsday.core.state.SearchState
import com.doomsday.core.state.reduce
import kotlin.test.Test
import kotlin.test.assertEquals
import kotlin.test.assertFalse
import kotlin.test.assertIs
import kotlin.test.assertNull
import kotlin.test.assertTrue

// ─── fixture helpers ─────────────────────────────────────────────────────────

private fun unit(dim: Int): FloatArray = FloatArray(EMBEDDING_DIMS).also { it[dim] = 1f }

/** Serialize a vector the way etl/embedding.py does: L2-normalized, little-endian float32. */
private fun encode(v: FloatArray): ByteArray {
    var sum = 0.0
    for (f in v) sum += (f * f).toDouble()
    val norm = kotlin.math.sqrt(sum).toFloat()
    val out = ByteArray(v.size * 4)
    var b = 0
    for (f in v) {
        val bits = (f / norm).toRawBits()
        out[b++] = (bits and 0xFF).toByte()
        out[b++] = ((bits shr 8) and 0xFF).toByte()
        out[b++] = ((bits shr 16) and 0xFF).toByte()
        out[b++] = ((bits shr 24) and 0xFF).toByte()
    }
    return out
}

private const val SYNCED = "living off borrowed time the clock tick faster"
private const val UNSYNCED = "the rest is empty with no brain"

/**
 * Build a synthetic doom.db in memory from the shipped SQLDelight schema. The external-content
 * fts5 index is populated with the canonical `rebuild` command (fts population runs through the
 * raw driver, mirroring how etl/ builds the shipped index and how SearchEngine queries it).
 */
private fun fixtureDriver(): JdbcSqliteDriver {
    val driver = JdbcSqliteDriver(JdbcSqliteDriver.IN_MEMORY)
    DoomDatabase.Schema.create(driver)
    val q = DoomDatabase(driver).doomsdayQueries
    q.insertArtist("a1", "MF DOOM", 0, 1)
    q.insertAlbum("al1", "a1", "Madvillainy", 2004, null, "album")
    q.insertTrack("t1", "al1", "Accordion", 1, 180_000, null, null, null)
    q.insertTrack("t2", "al1", "Meat Grinder", 2, 200_000, null, null, null)
    // line 1: synced, embedding ≈ unit(0); line 2: unsynced, embedding ≈ unit(1)
    q.insertLine(1, "t1", 0, 60_000, 64_000, SYNCED)
    q.insertEmbedding(1, encode(unit(0)))
    q.insertLine(2, "t1", 1, null, null, UNSYNCED)
    q.insertEmbedding(2, encode(unit(1)))
    q.insertMeta("schema_version", "1")
    q.insertMeta("dataset_sha256", "deadbeef")
    driver.execute(null, "INSERT INTO lyric_fts(lyric_fts) VALUES('rebuild')", 0)
    return driver
}

private fun fixtureEngine(): com.doomsday.core.search.SearchEngine {
    val driver = fixtureDriver()
    return com.doomsday.core.search.SearchEngine.build(DoomDatabase(driver), driver)
}

// ─── the headline: a known line returns its (trackId, tStartMs) ───────────────

class SearchEngineTest {
    private val engine = fixtureEngine()

    @Test fun semanticQueryReturnsKnownLineWithTimestamp() {
        val hits = engine.search(queryText = "", queryVec = unit(0))
        val top = hits.first()
        assertEquals("t1", top.trackId)
        assertEquals(1L, top.lineId)
        assertEquals(60_000L, top.tStartMs)   // the exact (trackId, tStartMs) the jump needs
        assertTrue(top.isJumpable)
    }

    @Test fun exactPhrasePinsAboveSemantic() {
        // Query vector points at line 1, but the text is a verbatim substring of line 2.
        val hits = engine.search(queryText = "no brain", queryVec = unit(0))
        assertEquals(2L, hits.first().lineId)
        assertEquals(com.doomsday.core.HitSource.EXACT, hits.first().source)
        // line 1 still present, as a semantic hit below the exact one.
        assertTrue(hits.any { it.lineId == 1L && it.source == com.doomsday.core.HitSource.SEMANTIC })
    }

    @Test fun unsyncedHitIsNotJumpable() {
        val hits = engine.search(queryText = "", queryVec = unit(1))
        val top = hits.first()
        assertEquals(2L, top.lineId)
        assertNull(top.tStartMs)
        assertFalse(top.isJumpable)
    }
}

class DatasetBrowseTest {
    @Test fun browseHierarchyAndMeta() {
        val ds = Dataset(fixtureDriver())
        assertEquals(1, ds.schemaVersion())
        assertEquals("deadbeef", ds.datasetSha256())
        assertEquals(listOf("MF DOOM"), ds.artists().map { it.name })
        assertEquals(listOf("Madvillainy"), ds.albums("a1").map { it.title })
        assertEquals(listOf("Accordion", "Meat Grinder"), ds.tracks("al1").map { it.title })
    }

    @Test fun playQueueFromEnqueuesAlbumOnwardWithArtist() {
        val ds = Dataset(fixtureDriver())
        val queue = ds.playQueueFrom("t1")   // hit on the album's first track
        assertEquals(listOf("t1", "t2"), queue.map { it.trackId })
        assertEquals("MF DOOM", queue.first().artistName)
        // A hit on the second track enqueues only from there onward.
        assertEquals(listOf("t2"), ds.playQueueFrom("t2").map { it.trackId })
    }
}

// ─── FSM reducers ────────────────────────────────────────────────────────────

class ReducerTest {
    @Test fun datasetOpenFsm() {
        assertEquals(
            DatasetState.Ready(1, "abc"),
            reduce(DatasetState.Opening, DatasetEvent.Opened(1, "abc")),
        )
        assertEquals(
            DatasetState.Failed(DatasetError.INTEGRITY),
            reduce(DatasetState.Opening, DatasetEvent.Failed(DatasetError.INTEGRITY)),
        )
    }

    @Test fun searchFsmHappyPath() {
        var s: SearchState = SearchState.Idle
        s = reduce(s, SearchEvent.Submit("borrowed time"))
        assertIs<SearchState.Encoding>(s)
        s = reduce(s, SearchEvent.Encoded)
        assertIs<SearchState.Searching>(s)
        s = reduce(s, SearchEvent.Completed(emptyList()))
        assertIs<SearchState.Results>(s)
    }

    @Test fun searchFsmBlankAndEncoderFailure() {
        assertEquals(
            SearchState.Failed("", SearchError.QUERY_EMPTY),
            reduce(SearchState.Idle, SearchEvent.Submit("   ")),
        )
        val failed = reduce(SearchState.Encoding("q"), SearchEvent.Failed(SearchError.ENCODER_FAILED))
        assertEquals(SearchState.Failed("q", SearchError.ENCODER_FAILED), failed)
    }

    @Test fun authFsm() {
        assertEquals(AuthState.Determining, reduce(AuthState.Unknown, AuthEvent.Request))
        assertEquals(AuthState.Authorized, reduce(AuthState.Determining, AuthEvent.Granted))
        assertEquals(AuthState.Unavailable, reduce(AuthState.Determining, AuthEvent.SubscriptionMissing))
    }
}

class PlaybackFsmTest {
    private fun t(id: String) = TrackRef(id, id, "MF DOOM")

    @Test fun jumpEnqueuesAlbumContextAndSeeks() {
        // Hit is track t2; queue becomes the album from t2 onward (spec: Jump enqueues context).
        val queue = listOf(t("t2"), t("t3"))
        val seek = Playback.jumpPositionMs(60_000)   // 60000 − 300 padding
        assertEquals(59_700L, seek)

        var s = reduce(PlaybackSession(), PlaybackEvent.StartQueue(queue, 0, seek))
        assertIs<PlaybackState.Loading>(s.state)
        s = reduce(s, PlaybackEvent.Loaded)
        val playing = assertIs<PlaybackState.Playing>(s.state)
        assertEquals("t2", playing.track.trackId)
        assertEquals(59_700L, playing.positionMs)
        assertTrue(s.hasNext)
        assertFalse(s.hasPrevious)

        s = reduce(s, PlaybackEvent.Next)
        assertEquals("t3", (s.state as PlaybackState.Loading).track.trackId)
    }

    @Test fun jumpPositionNeverNegative() {
        assertEquals(0L, Playback.jumpPositionMs(100))
    }

    @Test fun pauseResumePreservesPosition() {
        var s = reduce(PlaybackSession(), PlaybackEvent.StartQueue(listOf(t("t1")), 0, null))
        s = reduce(s, PlaybackEvent.Loaded)
        s = reduce(s, PlaybackEvent.PositionChanged(12_345))
        s = reduce(s, PlaybackEvent.Paused)
        assertEquals(12_345L, (s.state as PlaybackState.Paused).positionMs)
        s = reduce(s, PlaybackEvent.Resumed)
        assertEquals(12_345L, (s.state as PlaybackState.Playing).positionMs)
    }
}

class RetryPolicyTest {
    @Test fun exponentialBackoffWithCap() {
        val p = RetryPolicy(maxAttempts = 5, baseDelayMs = 1_000, capDelayMs = 60_000)
        assertEquals(0L, p.delayMsFor(1))
        assertEquals(1_000L, p.delayMsFor(2))
        assertEquals(8_000L, p.delayMsFor(5))
        assertTrue(p.shouldRetry(4))
        assertFalse(p.shouldRetry(5))
    }
}
