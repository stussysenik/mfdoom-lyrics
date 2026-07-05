"""Stage 4 — MiniLM line embeddings.

Encodes every lyric line to a 384-dim vector with all-MiniLM-L6-v2 and serializes it
under the byte-layout contract in `embedding.py` (L2-normalized little-endian float32).
The model is injected as a plain `encode` callable so tests run offline against a fake;
`load_model` builds the real one, pinned to CPU for run-to-run determinism (INV-7).
Output keys `(track_id, line_index)` match `DatasetBundle.embeddings` exactly.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence

import numpy as np
from numpy.typing import NDArray

from . import EMBEDDING_DIMS
from .embedding import serialize_vector
from .pack import TrackLyrics

MODEL_NAME = "sentence-transformers/all-MiniLM-L6-v2"

# raw (un-normalized) sentence embeddings; serialize_vector owns L2 normalization.
Encode = Callable[[list[str]], NDArray[np.float32]]


def load_model() -> Encode:
    """The real MiniLM encoder, pinned to CPU so repeated builds are byte-identical.

    Imported lazily so G0/G2 environments without the `embed` extra never pay for it.
    """
    from sentence_transformers import SentenceTransformer

    model = SentenceTransformer(MODEL_NAME, device="cpu")

    def encode(texts: list[str]) -> NDArray[np.float32]:
        vecs = model.encode(texts, batch_size=64, show_progress_bar=False, convert_to_numpy=True)
        return np.asarray(vecs, dtype=np.float32)

    return encode


def embed_lines(lyrics: Sequence[TrackLyrics], encode: Encode) -> dict[tuple[str, int], bytes]:
    """Embed every line across all tracks in one deterministic pass → serialized blobs.

    Iterates in the same stable (track_id, line_index) order the packer uses, so the
    encode batch — and therefore the resulting bytes — are reproducible.
    """
    keys: list[tuple[str, int]] = []
    texts: list[str] = []
    for tl in sorted(lyrics, key=lambda x: x.track_id):
        for ln in tl.lines:
            keys.append((tl.track_id, ln.line_index))
            texts.append(ln.text)
    if not texts:
        return {}

    vecs = encode(texts)
    if vecs.shape != (len(texts), EMBEDDING_DIMS):
        raise ValueError(f"encode returned {vecs.shape}, expected {(len(texts), EMBEDDING_DIMS)}")
    return {key: serialize_vector(vecs[i]) for i, key in enumerate(keys)}
