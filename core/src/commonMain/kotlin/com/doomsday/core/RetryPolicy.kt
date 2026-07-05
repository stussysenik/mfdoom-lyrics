package com.doomsday.core

/**
 * Typed retry policy shared by core and mirrored in the ETL (INV-6): retries are a
 * declared policy — max attempts + exponential backoff with a cap — never an inline loop.
 * Pure: [delayMsFor] computes the wait before a given 1-based attempt.
 */
data class RetryPolicy(
    val maxAttempts: Int = 5,
    val baseDelayMs: Long = 1_000,
    val capDelayMs: Long = 60_000,
) {
    init {
        require(maxAttempts >= 1) { "maxAttempts must be ≥ 1" }
        require(baseDelayMs >= 0 && capDelayMs >= baseDelayMs) { "invalid backoff bounds" }
    }

    /** Backoff before [attempt] (1-based). attempt 1 = 0 (immediate); then base·2^(n-2), capped. */
    fun delayMsFor(attempt: Int): Long {
        require(attempt in 1..maxAttempts) { "attempt $attempt out of 1..$maxAttempts" }
        if (attempt == 1) return 0
        var delay = baseDelayMs
        repeat(attempt - 2) {
            delay = if (delay >= capDelayMs) capDelayMs else delay * 2
        }
        return if (delay > capDelayMs) capDelayMs else delay
    }

    fun shouldRetry(attempt: Int): Boolean = attempt < maxAttempts
}
