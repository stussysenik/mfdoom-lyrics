"""Doomsday ETL — deterministic build-time pipeline producing the read-only doom.db kernel.

Stages are pure functions over an on-disk cache (INV-7). Nothing here runs at app time.
"""

__version__ = "0.1.0"

SCHEMA_VERSION = 1
EMBEDDING_DIMS = 384  # all-MiniLM-L6-v2; the memory-layout contract core reads.
