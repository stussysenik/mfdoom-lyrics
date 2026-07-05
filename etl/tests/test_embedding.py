import numpy as np
import pytest

from doomsday_etl import EMBEDDING_DIMS
from doomsday_etl.embedding import deserialize_vector, l2_normalize, serialize_vector


def _rand(seed: int) -> np.ndarray:
    rng = np.random.default_rng(seed)
    return rng.standard_normal(EMBEDDING_DIMS).astype(np.float32)


def test_serialized_length_is_the_contract() -> None:
    blob = serialize_vector(_rand(0))
    assert len(blob) == EMBEDDING_DIMS * 4 == 1536


def test_round_trip_within_tolerance() -> None:
    v = _rand(1)
    back = deserialize_vector(serialize_vector(v))
    expected = l2_normalize(v)
    assert np.allclose(back, expected, atol=1e-6)


def test_output_is_unit_length() -> None:
    back = deserialize_vector(serialize_vector(_rand(2)))
    assert np.isclose(np.linalg.norm(back), 1.0, atol=1e-6)


def test_little_endian_encoding() -> None:
    v = np.zeros(EMBEDDING_DIMS, dtype=np.float32)
    v[0] = 1.0  # after normalize stays 1.0 → float32 1.0 = 0x3F800000 LE = 00 00 80 3F
    blob = serialize_vector(v)
    assert blob[:4] == b"\x00\x00\x80\x3f"


def test_zero_vector_does_not_divide_by_zero() -> None:
    z = np.zeros(EMBEDDING_DIMS, dtype=np.float32)
    assert np.all(deserialize_vector(serialize_vector(z)) == 0.0)


def test_wrong_shape_rejected() -> None:
    with pytest.raises(ValueError):
        serialize_vector(np.zeros(128, dtype=np.float32))
    with pytest.raises(ValueError):
        deserialize_vector(b"\x00" * 100)
