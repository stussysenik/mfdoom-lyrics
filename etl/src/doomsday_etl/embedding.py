"""Line-embedding serialization — the byte-level memory-layout contract.

core/ loads every `line_embedding.vec` blob into one flat FloatArray and does brute-force
cosine. That is only correct and fast if every blob is EXACTLY the same shape and
endianness, and pre-normalized so cosine collapses to a dot product. This module is the
single writer of that contract; `deserialize` exists so a round-trip test can prove it.

Contract: 384 × float32, little-endian, L2-normalized → 1536 bytes.
"""

from __future__ import annotations

import numpy as np
from numpy.typing import NDArray

from . import EMBEDDING_DIMS

_BYTES_PER_VECTOR = EMBEDDING_DIMS * 4  # float32


def l2_normalize(vec: NDArray[np.float32]) -> NDArray[np.float32]:
    """Unit-length in float32. A zero vector stays zero (never divide by zero)."""
    v = vec.astype(np.float32, copy=False)
    norm = float(np.linalg.norm(v))
    if norm == 0.0:
        return v
    return (v / norm).astype(np.float32, copy=False)


def serialize_vector(vec: NDArray[np.float32]) -> bytes:
    """L2-normalize then pack as little-endian float32. Rejects wrong-dimension input."""
    if vec.shape != (EMBEDDING_DIMS,):
        raise ValueError(f"expected shape ({EMBEDDING_DIMS},), got {vec.shape}")
    unit = l2_normalize(vec)
    blob = unit.astype("<f4").tobytes()  # '<f4' pins little-endian regardless of host
    assert len(blob) == _BYTES_PER_VECTOR  # contract guard
    return blob


def deserialize_vector(blob: bytes) -> NDArray[np.float32]:
    """Inverse of serialize_vector (test/consumer side)."""
    if len(blob) != _BYTES_PER_VECTOR:
        raise ValueError(f"expected {_BYTES_PER_VECTOR} bytes, got {len(blob)}")
    return np.frombuffer(blob, dtype="<f4").astype(np.float32)
