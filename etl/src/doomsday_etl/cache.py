"""Content-addressed disk cache.

Separates the pure question "do I already have this?" from the impure act of fetching,
so every network stage is idempotent: a warm cache reproduces byte-identical inputs and
therefore (with a deterministic pack) a byte-identical doom.db (INV-7).
"""

from __future__ import annotations

import hashlib
from collections.abc import Callable
from pathlib import Path


class DiskCache:
    def __init__(self, root: Path) -> None:
        self._root = root

    def _path(self, namespace: str, key: str) -> Path:
        # Deterministic, collision-resistant, filesystem-safe filename.
        digest = hashlib.sha256(f"{namespace}\x00{key}".encode()).hexdigest()
        return self._root / namespace / f"{digest}.bin"

    def has(self, namespace: str, key: str) -> bool:
        return self._path(namespace, key).exists()

    def get(self, namespace: str, key: str) -> bytes | None:
        path = self._path(namespace, key)
        return path.read_bytes() if path.exists() else None

    def put(self, namespace: str, key: str, value: bytes) -> None:
        path = self._path(namespace, key)
        path.parent.mkdir(parents=True, exist_ok=True)
        # Atomic write so a crash mid-fetch never leaves a truncated cache entry.
        tmp = path.with_suffix(".tmp")
        tmp.write_bytes(value)
        tmp.replace(path)

    def get_or_fetch(self, namespace: str, key: str, fetch: Callable[[], bytes]) -> bytes:
        cached = self.get(namespace, key)
        if cached is not None:
            return cached
        value = fetch()
        self.put(namespace, key, value)
        return value
