from pathlib import Path

from doomsday_etl.cache import DiskCache


def test_fetch_once_then_serve_from_disk(tmp_path: Path) -> None:
    cache = DiskCache(tmp_path)
    calls = {"n": 0}

    def fetch() -> bytes:
        calls["n"] += 1
        return b"payload"

    assert cache.get_or_fetch("mb", "k", fetch) == b"payload"
    assert cache.get_or_fetch("mb", "k", fetch) == b"payload"
    assert calls["n"] == 1  # second call served from disk, fetch not re-invoked


def test_namespaces_isolated(tmp_path: Path) -> None:
    cache = DiskCache(tmp_path)
    cache.put("mb", "k", b"a")
    cache.put("lrc", "k", b"b")
    assert cache.get("mb", "k") == b"a"
    assert cache.get("lrc", "k") == b"b"
    assert cache.get("mb", "missing") is None
    assert cache.has("mb", "k") and not cache.has("mb", "missing")
