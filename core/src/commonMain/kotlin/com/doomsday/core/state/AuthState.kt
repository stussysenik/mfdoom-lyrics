package com.doomsday.core.state

/**
 * Adapter authorization FSM (playback spec: MusicKit models auth/subscription as states).
 * Vendor-neutral so it lives in core (INV-1/INV-6); the MusicKit adapter maps Apple's
 * authorization + subscription status onto these states. [Unavailable] = authorized but no
 * active subscription — a distinct state the UI renders with a recovery action.
 */
sealed interface AuthState {
    data object Unknown : AuthState
    data object Determining : AuthState
    data object Authorized : AuthState
    data object Denied : AuthState
    data object Unavailable : AuthState
}

sealed interface AuthEvent {
    data object Request : AuthEvent
    data object Granted : AuthEvent
    data object Denied : AuthEvent
    data object SubscriptionMissing : AuthEvent
}

fun reduce(state: AuthState, event: AuthEvent): AuthState = when (event) {
    AuthEvent.Request -> AuthState.Determining
    AuthEvent.Granted -> AuthState.Authorized
    AuthEvent.Denied -> AuthState.Denied
    AuthEvent.SubscriptionMissing -> AuthState.Unavailable
}
