package com.doomsday.core.state

import com.doomsday.core.PlaybackError
import com.doomsday.core.TrackRef
import com.doomsday.core.ports.PlaybackState

/**
 * Playback session FSM (playback spec). The queue is an immutable list + index owned here
 * (never in the read-only dataset); [state] is the observable sealed [PlaybackState]. A
 * lyric-jump makes the queue "the hit's album from that track onward" (spec: Jump enqueues
 * context) and seeks to the line start minus a fixed padding.
 */
data class PlaybackSession(
    val queue: List<TrackRef> = emptyList(),
    val index: Int = 0,
    val state: PlaybackState = PlaybackState.Idle,
    val pendingSeekMs: Long? = null,
) {
    val current: TrackRef? get() = queue.getOrNull(index)
    val hasNext: Boolean get() = index < queue.lastIndex
    val hasPrevious: Boolean get() = index > 0
}

sealed interface PlaybackEvent {
    /** Begin a queue at [index]; [seekToMs] is a pending seek applied once Playing (jump). */
    data class StartQueue(val queue: List<TrackRef>, val index: Int, val seekToMs: Long? = null) : PlaybackEvent
    data object Loaded : PlaybackEvent
    data class PositionChanged(val positionMs: Long) : PlaybackEvent
    data object Paused : PlaybackEvent
    data object Resumed : PlaybackEvent
    data object Next : PlaybackEvent
    data object Previous : PlaybackEvent
    data class Failed(val reason: PlaybackError) : PlaybackEvent
}

object Playback {
    const val SEEK_PADDING_MS = 300L

    /** Seek target for a lyric-jump: line start minus padding, never negative. */
    fun jumpPositionMs(tStartMs: Long): Long = (tStartMs - SEEK_PADDING_MS).coerceAtLeast(0)
}

fun reduce(session: PlaybackSession, event: PlaybackEvent): PlaybackSession = when (event) {
    is PlaybackEvent.StartQueue -> {
        val track = event.queue.getOrNull(event.index)
        if (track == null) session.copy(state = PlaybackState.Failed(null, PlaybackError.NoLocalFile))
        else PlaybackSession(event.queue, event.index, PlaybackState.Loading(track), event.seekToMs)
    }
    PlaybackEvent.Loaded -> session.current?.let { track ->
        val at = session.pendingSeekMs ?: 0L
        session.copy(state = PlaybackState.Playing(track, at), pendingSeekMs = null)
    } ?: session
    is PlaybackEvent.PositionChanged -> when (val s = session.state) {
        is PlaybackState.Playing -> session.copy(state = s.copy(positionMs = event.positionMs))
        is PlaybackState.Paused -> session.copy(state = s.copy(positionMs = event.positionMs))
        else -> session
    }
    PlaybackEvent.Paused -> when (val s = session.state) {
        is PlaybackState.Playing -> session.copy(state = PlaybackState.Paused(s.track, s.positionMs))
        else -> session
    }
    PlaybackEvent.Resumed -> when (val s = session.state) {
        is PlaybackState.Paused -> session.copy(state = PlaybackState.Playing(s.track, s.positionMs))
        else -> session
    }
    PlaybackEvent.Next ->
        if (session.hasNext) advance(session, session.index + 1) else session
    PlaybackEvent.Previous ->
        if (session.hasPrevious) advance(session, session.index - 1) else session
    is PlaybackEvent.Failed -> session.copy(state = PlaybackState.Failed(session.current, event.reason))
}

private fun advance(session: PlaybackSession, toIndex: Int): PlaybackSession {
    val track = session.queue[toIndex]
    return session.copy(index = toIndex, state = PlaybackState.Loading(track), pendingSeekMs = null)
}
