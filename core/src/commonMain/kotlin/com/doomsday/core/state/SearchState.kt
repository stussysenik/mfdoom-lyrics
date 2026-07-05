package com.doomsday.core.state

import com.doomsday.core.LyricHit

/**
 * Search FSM (lyric-search spec): Idle → Encoding → Searching → Results, with Failed as a
 * terminal typed-reason state (e.g. the Core ML encoder throwing). No boolean flags (INV-6).
 */
sealed interface SearchState {
    data object Idle : SearchState
    data class Encoding(val query: String) : SearchState
    data class Searching(val query: String) : SearchState
    data class Results(val query: String, val hits: List<LyricHit>) : SearchState
    data class Failed(val query: String, val reason: SearchError) : SearchState
}

enum class SearchError { ENCODER_FAILED, QUERY_EMPTY, INDEX_UNAVAILABLE }

sealed interface SearchEvent {
    data class Submit(val query: String) : SearchEvent
    data object Encoded : SearchEvent
    data class Completed(val hits: List<LyricHit>) : SearchEvent
    data class Failed(val reason: SearchError) : SearchEvent
    data object Cleared : SearchEvent
}

fun reduce(state: SearchState, event: SearchEvent): SearchState = when (event) {
    is SearchEvent.Submit ->
        if (event.query.isBlank()) SearchState.Failed("", SearchError.QUERY_EMPTY)
        else SearchState.Encoding(event.query)
    is SearchEvent.Encoded -> when (state) {
        is SearchState.Encoding -> SearchState.Searching(state.query)
        else -> state
    }
    is SearchEvent.Completed -> when (state) {
        is SearchState.Searching -> SearchState.Results(state.query, event.hits)
        else -> state
    }
    is SearchEvent.Failed -> SearchState.Failed(state.queryOrEmpty(), event.reason)
    is SearchEvent.Cleared -> SearchState.Idle
}

private fun SearchState.queryOrEmpty(): String = when (this) {
    is SearchState.Encoding -> query
    is SearchState.Searching -> query
    is SearchState.Results -> query
    is SearchState.Failed -> query
    SearchState.Idle -> ""
}
