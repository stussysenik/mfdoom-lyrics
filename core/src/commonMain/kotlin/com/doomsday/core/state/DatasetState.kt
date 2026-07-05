package com.doomsday.core.state

/**
 * Dataset-open FSM (library-browse spec): opening the bundled read-only doom.db is an
 * explicit state machine, never a blank screen or an untyped spinner.
 */
sealed interface DatasetState {
    data object Opening : DatasetState
    data class Ready(val schemaVersion: Int, val datasetSha256: String) : DatasetState
    data class Failed(val reason: DatasetError) : DatasetState
}

enum class DatasetError { MISSING, INTEGRITY, SCHEMA_MISMATCH }

sealed interface DatasetEvent {
    data class Opened(val schemaVersion: Int, val datasetSha256: String) : DatasetEvent
    data class Failed(val reason: DatasetError) : DatasetEvent
}

fun reduce(state: DatasetState, event: DatasetEvent): DatasetState = when (event) {
    is DatasetEvent.Opened -> DatasetState.Ready(event.schemaVersion, event.datasetSha256)
    is DatasetEvent.Failed -> DatasetState.Failed(event.reason)
}
