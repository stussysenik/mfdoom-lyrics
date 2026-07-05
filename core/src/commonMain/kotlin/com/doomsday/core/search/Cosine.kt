package com.doomsday.core.search

/** MiniLM all-MiniLM-L6-v2 embedding width; the memory-layout contract with etl/embed.py. */
const val EMBEDDING_DIMS: Int = 384

/**
 * Decode a `line_embedding.vec` blob: little-endian float32, L2-normalized (the exact
 * layout written by etl/embedding.py). Because both stored and query vectors are unit
 * vectors, cosine similarity is just their dot product — no per-vector renormalization.
 */
fun decodeVec(blob: ByteArray): FloatArray {
    val n = blob.size / 4
    val out = FloatArray(n)
    var b = 0
    for (i in 0 until n) {
        val bits = (blob[b].toInt() and 0xFF) or
            ((blob[b + 1].toInt() and 0xFF) shl 8) or
            ((blob[b + 2].toInt() and 0xFF) shl 16) or
            ((blob[b + 3].toInt() and 0xFF) shl 24)
        out[i] = Float.fromBits(bits)
        b += 4
    }
    return out
}

/** Dot product of [query] with the [dims]-length slice of [flat] starting at [offset]. */
fun dot(query: FloatArray, flat: FloatArray, offset: Int, dims: Int): Float {
    var acc = 0f
    for (i in 0 until dims) acc += query[i] * flat[offset + i]
    return acc
}
