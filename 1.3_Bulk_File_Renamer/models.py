"""Shared data types for the file organizer.

Kept deliberately small and framework-free so the rule engine, metadata
reader, and filesystem actors can all depend on these plain types
without coupling (Dependency Inversion).
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime


@dataclass(frozen=True)
class FileMeta:
    """Normalized attributes available to rule expressions.

    timezone-aware ``datetime`` values are used for period bucketing.

    Attributes:
        name: Full filename including extension.
        stem: Filename without extension.
        ext: Lowercased extension without the leading dot.
        size: File size in bytes.
        mtime: Last-modified time (aware UTC).
        taken: Photo capture time (aware UTC), fallback to mtime.
        dirname: Name of the immediate parent directory.
    """

    name: str
    stem: str
    ext: str
    size: int
    mtime: datetime
    taken: datetime
    dirname: str
