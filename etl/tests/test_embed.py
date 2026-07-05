import numpy as np
import pytest

from doomsday_etl import EMBEDDING_DIMS
from doomsday_etl.embed import embed_lines
from doomsday_etl.embedding import deserialize_vector, l2_normalize
from doomsday_etl.model import LyricLine
from doomsday_etl.pack import TrackLyrics


def _fake_encode(texts: list[str]) -> np.ndarray:
    """Deterministic stand-in for MiniLM: hash each text into a fixed 384-vec."""
    out = np.empty((len(texts), EMBEDDING_DIMS), dtype=np.float32)
    for i, t in enumerate(texts):
        out[i] = np.random.default_rng(abs(hash(t)) % (2**32)).standard_normal(EMBEDDING_DIMS)
    return out


def _lyrics() -> tuple[TrackLyrics, ...]:
    return (
        TrackLyrics("trk-b", (LyricLine(0, "second track line", 0, 1),)),
        TrackLyrics("trk-a", (LyricLine(0, "all caps", 0, 1), LyricLine(1, "man name", 1, 2))),
    )


def test_keys_cover_every_line() -> None:
    emb = embed_lines(_lyrics(), _fake_encode)
    assert set(emb) == {("trk-a", 0), ("trk-a", 1), ("trk-b", 0)}


def test_blobs_honor_the_contract() -> None:
    emb = embed_lines(_lyrics(), _fake_encode)
    for blob in emb.values():
        assert len(blob) == EMBEDDING_DIMS * 4
        assert np.isclose(np.linalg.norm(deserialize_vector(blob)), 1.0, atol=1e-6)


def test_stored_vector_is_the_normalized_encoder_output() -> None:
    text = "all caps"
    expected = l2_normalize(_fake_encode([text])[0])
    emb = embed_lines((TrackLyrics("trk-a", (LyricLine(0, text, 0, 1),)),), _fake_encode)
    assert np.allclose(deserialize_vector(emb[("trk-a", 0)]), expected, atol=1e-6)


def test_deterministic_across_runs() -> None:
    assert embed_lines(_lyrics(), _fake_encode) == embed_lines(_lyrics(), _fake_encode)


def test_empty_lyrics_yield_no_embeddings() -> None:
    assert embed_lines((), _fake_encode) == {}


def test_wrong_encoder_shape_rejected() -> None:
    with pytest.raises(ValueError):
        embed_lines(_lyrics(), lambda texts: np.zeros((len(texts), 128), dtype=np.float32))
