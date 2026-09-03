"""Secure directory scanning with size-bucketed, chunked content hashing.

Duplicate detection is made cheap by a two-tier strategy:

1. Files are first bucketed by **size**. Only files that share a size can
   be duplicates, so the vast majority of unique files are never hashed.
2. Within a size bucket, content is reduced to a SHA-256 digest in bounded
   chunks so hashing never loads a whole file into memory.

Security posture (OWASP - path traversal / data integrity):

- Symlinks are never followed; hidden files are skipped by default.
- All paths returned are relative to the scanned root, so downstream
  consumers cannot be tricked into touching files outside the scan.
- Hashing reads are bounded by a fixed chunk size to prevent unbounded
  memory use even on multi-gigabyte files.
"""

from __future__ import annotations

import hashlib
import os
from dataclasses import dataclass
from pathlib import Path

_CHUNK = 1024 * 1024  # 1 MiB

# Extension suffixes the tool will not hash by default (large/unstable).
_EXCLUDED_EXTS = {".iso", ".img", ".vhdx", ".log", ".tmp", ".cache", ".pyc", ".o", ".so", ".dll", ".exe"}


@dataclass(frozen=True)
class IndexedFile:
    """A scanned file.

    Attributes:
        rel_path: POSIX path relative to the scanned root.
        size: File size in bytes.
        digest: SHA-256 hex digest (empty if the file was size-unique and
            therefore never hashed).
    """

    rel_path: str
    size: int
    digest: str


@dataclass
class ScanResult:
    """Result of a scan.

    Attributes:
        files: All indexed files with a non-empty digest (candidates).
        total_size: Sum of the sizes of all hashed files.
        skipped: (rel_path, reason) pairs excluded from indexing.
    """

    files: list[IndexedFile]
    total_size: int
    skipped: list[tuple[str, str]]


class ScanError(Exception):
    """Raised when a directory tree cannot be scanned safely."""


def scan_tree(
    root: Path,
    include_hidden: bool = False,
    exclude_exts: set[str] | None = None,
    min_size: int = 0,
) -> ScanResult:
    """Scan ``root`` and return all content-hashed files.

    Args:
        root: Directory to scan.
        include_hidden: If True, also index dot-/tilde-prefixed files.
        exclude_exts: Optional set of lowercase extensions (with dot) to
            skip. Defaults to :data:`_EXCLUDED_EXTS`.
        min_size: Ignore files strictly smaller than this many bytes.

    Returns:
        A :class:`ScanResult`.

    Raises:
        ScanError: If ``root`` is not a directory or scanning fails.
    """
    if not root.is_dir():
        raise ScanError(f"Not a directory: {root}")
    root_abs = root.resolve()
    excluded = tuple(exclude_exts if exclude_exts is not None else _EXCLUDED_EXTS)

    size_buckets: dict[int, list[Path]] = {}
    skipped: list[tuple[str, str]] = []

    for dirpath, dirnames, filenames in os.walk(root_abs):
        # Never descend into hidden or symlinked directories.
        dirnames[:] = [
            d
            for d in dirnames
            if (include_hidden or _visible(d)) and not Path(dirpath, d).is_symlink()
        ]
        for name in filenames:
            if not include_hidden and not _visible(name):
                continue
            abs_path = Path(dirpath) / name
            rel = abs_path.relative_to(root_abs).as_posix()
            try:
                if os.path.islink(abs_path) or not os.path.isfile(abs_path):
                    skipped.append((rel, "symlink-or-non-regular"))
                    continue
                size = abs_path.stat().st_size
                if size < min_size:
                    skipped.append((rel, "below-min-size"))
                    continue
                if abs_path.suffix.lower() in excluded:
                    skipped.append((rel, "excluded-extension"))
                    continue
            except OSError as exc:
                skipped.append((rel, str(exc)))
                continue

            size_buckets.setdefault(size, []).append(abs_path)

    files: list[IndexedFile] = []
    total = 0
    for size, paths in size_buckets.items():
        if len(paths) < 2:
            continue  # size-unique -> cannot be a duplicate; skip hashing
        for p in paths:
            rel = p.relative_to(root_abs).as_posix()
            try:
                digest = _hash_file(p)
            except OSError as exc:
                skipped.append((rel, str(exc)))
                continue
            files.append(IndexedFile(rel, size, digest))
            total += size

    return ScanResult(files=files, total_size=total, skipped=skipped)


def _hash_file(path: Path) -> str:
    """Compute the SHA-256 of a file in bounded chunks."""
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        while chunk := handle.read(_CHUNK):
            digest.update(chunk)
    return digest.hexdigest()


def _visible(name: str) -> bool:
    """True if a name is not hidden (dot-prefixed or tilde backup)."""
    return not name.startswith(".") and not name.startswith("~")
