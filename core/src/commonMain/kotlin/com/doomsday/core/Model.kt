package com.doomsday.core

/**
 * Vendor-neutral reference to a playable track. Carries every identity a playback
 * adapter might need to resolve it (ISRC / Apple Music id for MusicKit, local_file for
 * the AVFoundation adapter) without any adapter leaking back into core (INV-1).
 */
data class TrackRef(
    val trackId: String,
    val title: String,
    val artistName: String,
    val isrc: String? = null,
    val appleMusicId: String? = null,
    val localFile: String? = null,
)

/** One search result. `tStartMs == null` ⇒ the source line is unsynced (no jump). */
data class LyricHit(
    val trackId: String,
    val lineId: Long,
    val text: String,
    val tStartMs: Long?,
    val score: Double,
    val source: HitSource,
) {
    /** Only synced hits expose a jump affordance (lyric-search spec). */
    val isJumpable: Boolean get() = tStartMs != null
}

enum class HitSource { EXACT, SEMANTIC }

/** Why a playback adapter could not fulfill a request. No silent fallback (playback spec). */
sealed interface PlaybackError {
    data object NoLocalFile : PlaybackError
    data object TrackNotInCatalog : PlaybackError
    data object NotAuthorized : PlaybackError
    data class Unknown(val message: String) : PlaybackError
}

/** Result of [com.doomsday.core.ports.PlaybackPort.load]. */
sealed interface LoadResult {
    data class Loaded(val durationMs: Long?) : LoadResult
    data class Failed(val reason: PlaybackError) : LoadResult
}
