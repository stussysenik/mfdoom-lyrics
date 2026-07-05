"""CLI for the live ETL data build — stages 1, 2, 4, 5 (audio analysis is stage 3, separate).

    uv run python -m doomsday_etl.run

Fetches the 9-persona discography from MusicBrainz (1 req/s, descriptive User-Agent,
RetryPolicy) and lyrics from LRCLIB (get→search fallback), disk-caching every response so a
warm cache re-runs offline and deterministically (INV-7). Embeds every lyric line with
MiniLM (stage 4), then packs a deterministic dist/doom.db (stage 5). Writes
dist/coverage.json and dist/manifest.json, then:

  * G1 — fails (exit 1) unless ≥8 albums resolved, including the four canonical DOOM records.
  * G2 — fails (exit 1) if lyric coverage < 90% or synced < 60% (the pack CoverageGate),
          otherwise writes a deterministic dist/doom.db and prints its dataset_sha256.

Stage 6 (Core ML query-encoder export) is `python -m doomsday_etl.encoder`, kept separate
so the deterministic pack never depends on the model-conversion toolchain.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

from . import SCHEMA_VERSION
from .cache import DiskCache
from .embed import embed_lines, load_model
from .http import MUSICBRAINZ_MIN_INTERVAL_S, JsonFetcher
from .pack import CoverageError, DatasetBundle, build_db
from .pipeline import collect_discography, collect_lyrics, coverage_report, curate, dedupe_recordings
from .retry import RetryPolicy

REQUIRED_ALBUMS = ("Operation: Doomsday", "Mm..Food", "Madvillainy", "The Mouse and the Mask")
MIN_ALBUMS = 8
LRCLIB_MIN_INTERVAL_S = 0.5  # polite pacing for a free community API


def main() -> int:
    etl_root = Path(__file__).resolve().parents[2]
    cache = DiskCache(etl_root / "cache")
    dist = etl_root / "dist"
    dist.mkdir(parents=True, exist_ok=True)

    mb = JsonFetcher(cache, retry=RetryPolicy(), min_interval_s=MUSICBRAINZ_MIN_INTERVAL_S)
    lrc = JsonFetcher(cache, retry=RetryPolicy(), min_interval_s=LRCLIB_MIN_INTERVAL_S)
    try:
        print("stage 1/6: discography (MusicBrainz)…", flush=True)
        disc = dedupe_recordings(collect_discography(mb.fetch_json))
        print(
            f"  {len(disc.artists)} artists, {len(disc.albums)} albums, {len(disc.tracks)} tracks",
            flush=True,
        )
        print("stage 2/6: lyrics (LRCLIB)…", flush=True)
        lyrics = collect_lyrics(lrc.fetch_json_optional, disc)
        print(f"  {len(lyrics.tracks)} tracks resolved lyrics", flush=True)
    finally:
        mb.close()
        lrc.close()

    # Drop non-lyric-bearing releases (instrumental beat-tapes, remix EPs) that MusicBrainz
    # tags as plain albums/EPs but LRCLIB cannot match — a mechanical, content-derived filter.
    disc, lyrics = curate(disc, lyrics)
    print(f"  {len(disc.albums)} lyric-bearing releases kept after curation", flush=True)

    print("stage 4/6: embeddings (MiniLM, CPU)…", flush=True)
    embeddings = embed_lines(lyrics.tracks, load_model())
    print(f"  {len(embeddings)} line embeddings", flush=True)

    bundle = DatasetBundle(
        disc.artists, disc.albums, disc.tracks, lyrics.tracks,
        embeddings=embeddings,
        instrumental_track_ids=lyrics.instrumental_ids,
    )
    report = coverage_report(bundle, REQUIRED_ALBUMS)
    (dist / "coverage.json").write_text(json.dumps(report, indent=2, sort_keys=True))
    print(json.dumps(report, indent=2, sort_keys=True), flush=True)

    # G1: enough of the discography, including the canonical records.
    if len(bundle.albums) < MIN_ALBUMS or not report["required_albums_present"]:
        print(
            f"G1 FAILED: {len(bundle.albums)} albums (need ≥{MIN_ALBUMS}); "
            f"missing required: {report['required_albums_missing']}",
            file=sys.stderr,
        )
        return 1

    # G2: the coverage gate is the loud failure.
    try:
        dataset_sha = build_db(bundle, dist / "doom.db")
    except CoverageError as exc:
        print(f"G2 FAILED (coverage gate): {exc}", file=sys.stderr)
        return 1

    # manifest.json is the INV-7 determinism receipt: same cache → same dataset_sha256.
    manifest = {
        "schema_version": SCHEMA_VERSION,
        "dataset_sha256": dataset_sha,
        "counts": {**report["counts"], "line_embeddings": len(embeddings)},
        "coverage": report["coverage"],
    }
    (dist / "manifest.json").write_text(json.dumps(manifest, indent=2, sort_keys=True))
    print(f"G1+G2 OK — dist/doom.db built, dataset_sha256={dataset_sha}", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
