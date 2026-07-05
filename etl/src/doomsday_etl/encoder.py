"""Stage 6 — export the runtime query encoder to Core ML, with a parity gate.

The app must embed a search query on-device, offline (INV-3), with the *same* geometry the
build-time line embeddings live in — otherwise cosine search is meaningless. So we convert
the identical all-MiniLM-L6-v2 to `QueryEncoder.mlpackage` and bundle its WordPiece
`vocab.txt`, then assert Core ML output matches sentence-transformers to cosine ≥ 0.999 on
a fixed probe set. If parity slips, the export fails loudly rather than shipping a skewed
encoder.

The model graph is `input_ids, attention_mask → mean-pool(masked) → L2-normalize → 384-d`,
matching sentence-transformers' pooling so the two encoders are interchangeable.
"""

from __future__ import annotations

from collections.abc import Sequence
from pathlib import Path
from typing import Any

import numpy as np
from numpy.typing import NDArray

from . import EMBEDDING_DIMS
from .embed import MODEL_NAME

MAX_SEQ = 128  # queries and lyric lines are short; 128 WordPiece tokens is ample headroom.
PARITY_THRESHOLD = 0.999
# Fixed probes spanning short/long, in/out of the DOOM lexicon — parity must hold on all.
PROBES = (
    "all caps when you spell the man name",
    "beef rap could lead to getting teeth capped",
    "just remember all caps when you spell the man name",
    "a villain never fears",
    "one",
)


class ParityError(RuntimeError):
    pass


def _register_new_ones() -> None:
    """Teach coremltools the scalar `Tensor.new_ones` the mask builder emits (idempotent).

    Newer transformers construct attention masks via `q_idx.new_ones((), dtype=bool)`, an op
    coremltools 9 doesn't ship a converter for. It is a rank-0 constant `True`; everything
    else about the BERT graph converts natively.
    """
    from coremltools.converters.mil import Builder as mb
    from coremltools.converters.mil.frontend.torch.ops import _get_inputs
    from coremltools.converters.mil.frontend.torch.torch_op_registry import (
        _TORCH_OPS_REGISTRY,
        register_torch_op,
    )

    if "new_ones" in _TORCH_OPS_REGISTRY.name_to_func_mapping:
        return

    @register_torch_op
    def new_ones(context, node):  # type: ignore[no-untyped-def]
        shape = _get_inputs(context, node)[1]
        if not isinstance(shape, list) or len(shape) == 0:  # new_ones((), …) → scalar True
            context.add(mb.const(val=True, name=node.name))
            return
        context.add(mb.fill(shape=mb.concat(values=shape, axis=0), value=1.0, name=node.name))


def _build_traced_module(model: Any) -> Any:
    """Wrap the sentence-transformers BERT in a masked-mean-pool + normalize graph and trace it."""
    import torch
    import torch.nn.functional as F

    bert = model[0].auto_model.eval().to("cpu")

    class Encoder(torch.nn.Module):
        def __init__(self, m: torch.nn.Module) -> None:
            super().__init__()
            self.m = m

        def forward(
            self, input_ids: torch.Tensor, attention_mask: torch.Tensor
        ) -> torch.Tensor:
            hidden = self.m(input_ids=input_ids, attention_mask=attention_mask).last_hidden_state
            mask = attention_mask.unsqueeze(-1).to(hidden.dtype)
            pooled = (hidden * mask).sum(1) / mask.sum(1).clamp(min=1e-9)
            return F.normalize(pooled, p=2, dim=1)

    enc = Encoder(bert).eval()
    example = _tokenize(model, ["all caps when you spell the man name"])
    with torch.no_grad():
        return torch.jit.trace(enc, (example[0], example[1]))  # type: ignore[no-untyped-call]


def _tokenize(model: Any, texts: list[str]) -> Any:
    """WordPiece-tokenize to fixed MAX_SEQ (input_ids, attention_mask) as int32 tensors."""
    import torch

    feats = model.tokenizer(
        texts, padding="max_length", truncation=True, max_length=MAX_SEQ, return_tensors="pt"
    )
    return feats["input_ids"].to(torch.int32), feats["attention_mask"].to(torch.int32)


def _write_vocab(tokenizer: Any, path: Path) -> None:
    """Emit WordPiece vocab.txt in canonical BERT layout: one token per line, line index = id.

    The runtime tokenizer in `apps/ios` reads this to map query text → the same ids the Core ML
    encoder was traced against, so the ordering must be the tokenizer's own id assignment.
    """
    ordered = sorted(tokenizer.get_vocab().items(), key=lambda kv: kv[1])
    path.write_text("\n".join(token for token, _ in ordered) + "\n", encoding="utf-8")


def cosine_parity(a: NDArray[np.float32], b: NDArray[np.float32]) -> list[float]:
    """Row-wise cosine between two (n, 384) matrices of (near-)unit vectors."""
    return [float(np.dot(a[i], b[i])) for i in range(a.shape[0])]


def assert_parity(cosines: Sequence[float], threshold: float = PARITY_THRESHOLD) -> float:
    """Return the worst cosine; raise ParityError if it falls under the threshold."""
    worst = min(cosines)
    if worst < threshold:
        raise ParityError(f"Core ML parity {worst:.6f} < {threshold} — encoder skewed")
    return worst


def export_query_encoder(out_dir: Path, *, model: Any | None = None) -> float:
    """Convert MiniLM → QueryEncoder.mlpackage + vocab.txt in out_dir. Returns worst parity cosine.

    Raises ParityError if Core ML and sentence-transformers disagree beyond tolerance.
    """
    import coremltools as ct
    from sentence_transformers import SentenceTransformer

    _register_new_ones()
    st = model if model is not None else SentenceTransformer(MODEL_NAME, device="cpu")

    traced = _build_traced_module(st)
    seq = ct.RangeDim(lower_bound=1, upper_bound=MAX_SEQ, default=MAX_SEQ)
    mlmodel = ct.convert(
        traced,
        inputs=[
            ct.TensorType(name="input_ids", shape=(1, seq), dtype=np.int32),
            ct.TensorType(name="attention_mask", shape=(1, seq), dtype=np.int32),
        ],
        outputs=[ct.TensorType(name="embedding")],
        minimum_deployment_target=ct.target.iOS16,
        compute_units=ct.ComputeUnit.CPU_ONLY,
    )

    out_dir.mkdir(parents=True, exist_ok=True)
    mlmodel.save(str(out_dir / "QueryEncoder.mlpackage"))
    _write_vocab(st.tokenizer, out_dir / "vocab.txt")

    reference = np.asarray(st.encode(list(PROBES), normalize_embeddings=True), dtype=np.float32)
    coreml = np.empty((len(PROBES), EMBEDDING_DIMS), dtype=np.float32)
    for i, probe in enumerate(PROBES):
        ids, attn = _tokenize(st, [probe])
        out = mlmodel.predict(
            {"input_ids": ids.numpy().astype(np.int32), "attention_mask": attn.numpy().astype(np.int32)}
        )
        coreml[i] = next(iter(out.values())).reshape(-1)
    return assert_parity(cosine_parity(coreml, reference))


def main() -> int:
    out_dir = Path(__file__).resolve().parents[2] / "dist"
    print("stage 6/6: export Core ML query encoder…", flush=True)
    worst = export_query_encoder(out_dir)
    print(
        f"OK — {out_dir/'QueryEncoder.mlpackage'} + vocab.txt written; "
        f"worst parity cosine {worst:.6f} ≥ {PARITY_THRESHOLD}",
        flush=True,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
