import numpy as np
import pytest

from doomsday_etl import EMBEDDING_DIMS
from doomsday_etl.encoder import (
    PARITY_THRESHOLD,
    ParityError,
    assert_parity,
    cosine_parity,
)


def _unit(seed: int, n: int) -> np.ndarray:
    v = np.random.default_rng(seed).standard_normal((n, EMBEDDING_DIMS)).astype(np.float32)
    return v / np.linalg.norm(v, axis=1, keepdims=True)


def test_identical_matrices_are_perfectly_parallel() -> None:
    a = _unit(0, 4)
    assert cosine_parity(a, a) == pytest.approx([1.0] * 4, abs=1e-5)


def test_assert_parity_returns_worst_when_above_threshold() -> None:
    assert assert_parity([0.9999, 1.0, 0.99991]) == pytest.approx(0.9999)


def test_assert_parity_raises_below_threshold() -> None:
    with pytest.raises(ParityError):
        assert_parity([1.0, 0.5, 0.9999])


def test_threshold_is_the_doctrine_floor() -> None:
    assert PARITY_THRESHOLD == 0.999
