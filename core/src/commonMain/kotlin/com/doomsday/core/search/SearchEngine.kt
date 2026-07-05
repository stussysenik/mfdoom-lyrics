package com.doomsday.core.search

import app.cash.sqldelight.db.QueryResult
import app.cash.sqldelight.db.SqlCursor
import app.cash.sqldelight.db.SqlDriver
import com.doomsday.core.HitSource
import com.doomsday.core.LyricHit
import com.doomsday.core.db.DoomDatabase

/** A single decoded line vector plus the metadata a hit needs to address playback. */
data class LineVector(
    val lineId: Long,
    val trackId: String,
    val tStartMs: Long?,
    val text: String,
    val vec: ByteArray,
) {
    override fun equals(other: Any?): Boolean = this === other
    override fun hashCode(): Int = lineId.hashCode()
}

/**
 * All line embeddings loaded once into a flat [FloatArray] (design: ~13k lines × 384 dims is
 * brute-force in well under 10 ms — no ANN index, no native vector extension). Metadata lives
 * in parallel arrays to keep the hot loop over `flat` allocation-free.
 */
class SemanticIndex private constructor(
    val size: Int,
    private val flat: FloatArray,
    private val lineIds: LongArray,
    private val trackIds: Array<String>,
    private val tStart: Array<Long?>,
    private val texts: Array<String>,
) {
    fun topK(query: FloatArray, k: Int): List<LyricHit> {
        require(query.size == EMBEDDING_DIMS) { "query must be $EMBEDDING_DIMS-dim, was ${query.size}" }
        val hits = ArrayList<LyricHit>(size)
        for (i in 0 until size) {
            val score = dot(query, flat, i * EMBEDDING_DIMS, EMBEDDING_DIMS).toDouble()
            hits.add(LyricHit(trackIds[i], lineIds[i], texts[i], tStart[i], score, HitSource.SEMANTIC))
        }
        hits.sortByDescending { it.score }
        return if (hits.size > k) hits.subList(0, k).toList() else hits
    }

    companion object {
        fun from(rows: List<LineVector>): SemanticIndex {
            val n = rows.size
            val flat = FloatArray(n * EMBEDDING_DIMS)
            val ids = LongArray(n)
            val tracks = Array(n) { "" }
            val starts = arrayOfNulls<Long>(n)
            val texts = Array(n) { "" }
            rows.forEachIndexed { i, row ->
                val v = decodeVec(row.vec)
                require(v.size == EMBEDDING_DIMS) { "line ${row.lineId}: ${v.size}-dim vec, expected $EMBEDDING_DIMS" }
                v.copyInto(flat, i * EMBEDDING_DIMS)
                ids[i] = row.lineId
                tracks[i] = row.trackId
                starts[i] = row.tStartMs
                texts[i] = row.text
            }
            return SemanticIndex(n, flat, ids, tracks, starts, texts)
        }
    }
}

/**
 * Hybrid on-device search (lyric-search spec): FTS5 exact/prefix matches, ranked above
 * brute-force cosine over the semantic index. Fully offline — no network on this path (INV-3).
 */
class SearchEngine private constructor(
    private val driver: SqlDriver,
    private val index: SemanticIndex,
) {
    /** Sentinel score placing verbatim FTS hits above any cosine similarity (≤ 1.0). */
    private val exactScore = 2.0

    fun search(queryText: String, queryVec: FloatArray?, limit: Int = 20): List<LyricHit> {
        val exact = if (queryText.isBlank()) emptyList() else ftsHits(queryText, limit)
        val exactIds = exact.mapTo(HashSet(exact.size)) { it.lineId }
        val semantic = queryVec?.let { index.topK(it, limit + exactIds.size) }.orEmpty()

        val merged = ArrayList<LyricHit>(limit)
        merged.addAll(exact)
        for (h in semantic) {
            if (merged.size >= limit) break
            if (h.lineId !in exactIds) merged.add(h)
        }
        return if (merged.size > limit) merged.subList(0, limit).toList() else merged
    }

    /**
     * FTS5 `MATCH` via the raw driver — SQLDelight 2.0.2 can't code-generate an fts5 MATCH
     * result type (its generator stack-overflows), so this one query stays hand-bound. Phrase
     * quoting makes the whole query match as a contiguous token run (verbatim substring) and
     * keeps query punctuation from being read as FTS5 operators.
     */
    private fun ftsHits(queryText: String, limit: Int): List<LyricHit> {
        val phrase = "\"" + queryText.replace("\"", "\"\"") + "\""
        return driver.executeQuery(
            identifier = null,
            sql = FTS_SQL,
            mapper = { cursor ->
                val hits = ArrayList<LyricHit>()
                while (cursor.next().value) {
                    hits.add(
                        LyricHit(
                            trackId = cursor.getString(1)!!,
                            lineId = cursor.getLong(0)!!,
                            text = cursor.getString(3)!!,
                            tStartMs = cursor.getLong(2),
                            score = exactScore,
                            source = HitSource.EXACT,
                        ),
                    )
                }
                QueryResult.Value(hits)
            },
            parameters = 2,
        ) {
            bindString(0, phrase)
            bindLong(1, limit.toLong())
        }.value
    }

    companion object {
        private const val FTS_SQL =
            "SELECT ll.id, ll.track_id, ll.t_start_ms, ll.text " +
                "FROM lyric_fts f JOIN lyric_line ll ON ll.id = f.rowid " +
                "WHERE lyric_fts MATCH ? LIMIT ?"

        fun build(db: DoomDatabase, driver: SqlDriver): SearchEngine {
            val rows = db.doomsdayQueries.allLineVectors().executeAsList().map {
                LineVector(it.line_id, it.track_id, it.t_start_ms, it.text, it.vec)
            }
            return SearchEngine(driver, SemanticIndex.from(rows))
        }
    }
}
