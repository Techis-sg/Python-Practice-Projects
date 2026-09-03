"""Secure, path-safe directory traversal and content indexing.

This module walks a directory tree and produces a content-addressed map
of files (relative path -> snapshot). It is deliberately defensive about
filesystem and path concerns because this is the trust boundary of the
tool: a malicious or malformed tree must never cause a path escape,
unbounded memory use, or a symlink following outside the scanned root.
"""

from __future__ import annotations

import hashlib
import os
from dataclasses import dataclass
from pathlib import Path

_CHUNK = 1024 * 1024  # 1 MiB, bounded read to prevent unbounded memory use.


@dataclass(frozen=True)
class FileSnapshot:
    """Content fingerprint and metadata for one file.

    Attributes:
        rel_path: Path relative to the scanned root, POSIX-normalised.
        digest: SHA-256 hex digest of the file contents.
        size: Size of the file in bytes (fast-path discriminator).
    """

    rel_path: str
    digest: str
    size: int


class ScanError(Exception):
    """Raised when a directory tree cannot be traversed safely/fully."""


def index_tree(root: Path) -> dict[str, FileSnapshot]:
    """Build a content-addressed map of every regular file under ``root``.

    ``core``-relative POSIX paths are used as keys so comparisons are
    platform-independent. Symlinks are never followed (OWASP - prevents
    path traversal and out-of-tree reads).

    Args:
        root: The directory to scan; must exist and be a directory.

    Returns:
        Mapping of POSIX relative path to :class:`FileSnapshot`.

    Raises:
        ScanError: If ``root`` is not a directory or any file cannot be
            hashed.
    """
    if not root.is_dir():
        raise ScanError(f"Not a directory: {root}")

    root_abs = root.resolve()
    index: dict[str, FileSnapshot] = {}

    for dirpath, dirnames, filenames in os.walk(root_abs):
        # Never descend into hidden dirs OR symlinked dirs. Following a
        # symlink could traverse outside the scanned root (OWASP - path
        # traversal), so it is explicitly excluded.
        dirnames[:] = [
            d
            for d in dirnames
            if _is_visible(d) and not Path(dirpath, d).is_symlink()
        ]
        for name in filenames:
            if not _is_visible(name):
                continue
            abs_path = Path(dirpath) / name
            rel = abs_path.relative_to(root_abs).as_posix()
            snapshot = _snapshot(abs_path, rel)
            if snapshot is not None:
                index[rel] = snapshot

    return index


def _snapshot(abs_path: Path, rel: str) -> FileSnapshot | None:
    """Hash one regular file, ignoring symlinks to avoid out-of-root reads.

    Returns ``None`` for symlinks / non-regular files, which are
    deliberately omitted (do not follow links out of the scanned root).
    """
    try:
        if os.path.islink(abs_path) or not os.path.isfile(abs_path):
            return None
        stat = abs_path.stat()
        digest = _hash_file(abs_path)
    except OSError as exc:
        raise ScanError(f"Failed to hash {rel}: {exc}") from exc
    return FileSnapshot(rel, digest, stat.st_size)


def _hash_file(path: Path) -> str:
    """Compute the SHA-256 of a file in bounded chunks.

    Raises:
        OSError: On any read failure.
    """
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        while chunk := handle.read(_CHUNK):
            digest.update(chunk)
    return digest.hexdigest()


def _is_visible(name: str) -> bool:
    """Exclude dot-entries (hidden/system) to keep syncs predictable."""
    return not name.startswith(".") and not name.startswith("~")
