"""Typed retry policy — a value, not a control-flow tangle (INV-6: no inline retry loops).

The delay schedule is a pure function of the attempt number, so it is unit-testable and
mirrors the Kotlin `RetryPolicy` in core/. The actual sleeping/looping is done by a thin
driver that consumes this policy; the policy itself never performs I/O.
"""

from __future__ import annotations

from collections.abc import Set
from dataclasses import dataclass, field

# HTTP statuses worth retrying: rate-limit + transient server errors.
_DEFAULT_RETRYABLE: frozenset[int] = frozenset({429, 500, 502, 503, 504})


@dataclass(frozen=True, slots=True)
class RetryPolicy:
    max_attempts: int = 5
    base_seconds: float = 1.0
    cap_seconds: float = 60.0
    retry_on_status: Set[int] = field(default=_DEFAULT_RETRYABLE)

    def __post_init__(self) -> None:
        if self.max_attempts < 1:
            raise ValueError("max_attempts must be >= 1")
        if self.base_seconds <= 0 or self.cap_seconds <= 0:
            raise ValueError("base_seconds and cap_seconds must be > 0")

    def delay_before_retry(self, attempt: int) -> float:
        """Seconds to wait after `attempt` (1-based) failed, before the next try.

        Exponential: base * 2^(attempt-1), clamped to cap. Deterministic (no jitter) so
        the ETL stays reproducible and the schedule is testable.
        """
        if attempt < 1:
            raise ValueError("attempt is 1-based; must be >= 1")
        return float(min(self.cap_seconds, self.base_seconds * (2 ** (attempt - 1))))

    def should_retry(self, attempt: int, status: int | None) -> bool:
        """True if another attempt is allowed. status=None means a transport error (timeout)."""
        if attempt >= self.max_attempts:
            return False
        return status is None or status in self.retry_on_status
