import pytest

from doomsday_etl.retry import RetryPolicy


def test_exponential_backoff_schedule() -> None:
    p = RetryPolicy(max_attempts=5, base_seconds=1.0, cap_seconds=60.0)
    assert [p.delay_before_retry(a) for a in range(1, 6)] == [1.0, 2.0, 4.0, 8.0, 16.0]


def test_backoff_clamped_to_cap() -> None:
    p = RetryPolicy(base_seconds=1.0, cap_seconds=10.0)
    assert p.delay_before_retry(10) == 10.0  # 2^9 = 512 → clamped


def test_should_retry_respects_attempt_ceiling() -> None:
    p = RetryPolicy(max_attempts=3)
    assert p.should_retry(2, 503) is True
    assert p.should_retry(3, 503) is False  # last attempt: no more retries


def test_should_retry_status_filter() -> None:
    p = RetryPolicy(max_attempts=5)
    assert p.should_retry(1, 429) is True   # rate limited → retry
    assert p.should_retry(1, 404) is False  # client error → give up
    assert p.should_retry(1, None) is True  # transport timeout → retry


def test_invalid_config_rejected() -> None:
    with pytest.raises(ValueError):
        RetryPolicy(max_attempts=0)
    with pytest.raises(ValueError):
        RetryPolicy(base_seconds=0)
    with pytest.raises(ValueError):
        RetryPolicy().delay_before_retry(0)
