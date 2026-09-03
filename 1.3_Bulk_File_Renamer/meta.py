"""File metadata extraction (EXIF date, type, size) with safe fallback.

The metadata source ordering is deliberately conservative: for images we
prefer the EXIF "DateTimeOriginal" (when the photo was taken) over the
filesystem modified time, since the latter can be trivially altered or
lost when copying files. For everything else we fall back to mtime.

Pillow is the official, actively-maintained imaging library and the only
external dependency. It is imported lazily so files that never need image
metadata (or a deployment without Pillow) still work.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

from models import FileMeta

# Column tag id for DateTimeOriginal in the EXIF IFD.
_EXIF_DATETIME_ORIGINAL = 36867
_EXIF_DATETIME = 306  # "DateTime" (digitized / modified)


@dataclass(frozen=True)
class FileMetadata:
    """Extracted, normalized metadata for a single file.

    Attributes:
        extra: The :class:`FileMeta` model consumed by rule evaluation.
        has_exif: Whether the timestamp came from EXIF (vs mtime).
    """

    extra: FileMeta
    has_exif: bool


class MetadataError(Exception):
    """Raised when a file's metadata cannot be read safely."""


def read_metadata(path: Path) -> FileMetadata:
    """Read normalized metadata for ``path``.

    Args:
        path: The file to inspect (must be a regular file).

    Returns:
        A :class:`FileMetadata` with PIL-friendly normalized fields.

    Raises:
        MetadataError: If the path is not a regular file or cannot be
            read as an image when required.
    """
    try:
        stat = path.stat()
    except OSError as exc:
        raise MetadataError(f"Cannot stat {path}: {exc}") from exc
    if not os.path.isfile(path):
        raise MetadataError(f"Not a regular file: {path}")

    size = stat.st_size
    mtime = _utc_from_epoch(stat.st_mtime)
    ext = path.suffix.lower().lstrip(".")

    taken, has_exif = _exif_datetime(path, mtime)
    return FileMetadata(
        extra=FileMeta(
            name=path.name,
            stem=path.stem,
            ext=ext,
            size=size,
            mtime=mtime,
            taken=taken,
            dirname=path.parent.name or "",
        ),
        has_exif=has_exif,
    )


def _exif_datetime(path: Path, mtime: datetime) -> tuple[datetime, bool]:
    """Return (capture time, was_it_exif); falls back to ``mtime``.

    Only image files with EXIF are consulted. Non-images or images
    without a capture timestamp yield ``(mtime, False)``.
    """
    if path.suffix.lower() not in {".jpg", ".jpeg", ".tif", ".tiff", ".webp"}:
        return mtime, False

    try:
        from PIL import Image
    except ImportError:
        return mtime, False  # graceful: Pillow absent

    try:
        with Image.open(path) as image:
            raw = image.getexif() if hasattr(image, "getexif") else {}
            stamp = raw.get(_EXIF_DATETIME_ORIGINAL) or raw.get(_EXIF_DATETIME)
    except Exception:
        # Corrupt/unreadable image headers are not fatal: fall back to mtime.
        return mtime, False

    if not stamp:
        return mtime, False

    try:
        parsed = datetime.strptime(str(stamp), "%Y:%m:%d %H:%M:%S")
    except ValueError:
        return mtime, False
    # EXIF stores naive local wall-clock time; we tag it as UTC for a
    # stable ordering key, which is a deliberate, documented simplification.
    return parsed.replace(tzinfo=timezone.utc), True


def _utc_from_epoch(epoch: float) -> datetime:
    """Convert a POSIX timestamp to an aware UTC datetime."""
    return datetime.fromtimestamp(epoch, tz=timezone.utc)
