package com.doomsday.core.ports

import com.doomsday.core.LoadResult
import com.doomsday.core.PlaybackError
import com.doomsday.core.TrackRef
import kotlinx.coroutines.flow.StateFlow

/**
 * The single seam through which all playback flows (INV-2). Vendor players
 * (MusicKit, AVFoundation) exist only as adapters in `apps/ios/**/Adapters/` that
 * implement this interface — `core/` never names a vendor SDK (INV-1).
 */
interface PlaybackPort {
    suspend fun load(track: TrackRef): LoadResult
    fun play()
    fun pause()
    suspend fun seek(positionMs: Long)
    val state: StateFlow<PlaybackState>
}

/** Observable player state — a sealed hierarchy, never paired boolean flags (INV-6). */
sealed interface PlaybackState {
    data object Idle : PlaybackState
    data class Loading(val track: TrackRef) : PlaybackState
    data class Playing(val track: TrackRef, val positionMs: Long) : PlaybackState
    data class Paused(val track: TrackRef, val positionMs: Long) : PlaybackState
    data class Failed(val track: TrackRef?, val reason: PlaybackError) : PlaybackState
}

/** Embeds a free-text query into the same 384-dim space as the precomputed line vectors. */
interface QueryEncoderPort {
    suspend fun encode(text: String): FloatArray
}
