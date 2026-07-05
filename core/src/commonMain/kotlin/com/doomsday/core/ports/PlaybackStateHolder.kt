package com.doomsday.core.ports

import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow

/**
 * A vendor-neutral [StateFlow] cell for playback adapters. A Swift adapter can't easily
 * construct a Kotlin `MutableStateFlow` to satisfy [PlaybackPort.state], so core hands it
 * this holder: the adapter emits through [set] and returns [flow] for the port's `state`.
 * Neutral by construction (no vendor type), so it stays inside core (INV-1).
 */
class MutablePlaybackState(initial: PlaybackState = PlaybackState.Idle) {
    private val _flow = MutableStateFlow(initial)
    val flow: StateFlow<PlaybackState> get() = _flow
    fun set(state: PlaybackState) { _flow.value = state }
    val current: PlaybackState get() = _flow.value
}
