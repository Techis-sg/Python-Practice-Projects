"""Diff engine: categorize differences between a source and target tree.

The diff is computed *source-relative*: it answers "what must happen to
make ``target`` match ``source``". Classification is purely by content
(SHA-256), never by timestamps, so identical content is always equal
regardless of modified times.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from index import FileSnapshot


@dataclass(frozen=True)
class DiffResult:
    """Categorized differences that would reconcile ``target`` to ``source``.

    Attributes:
        added: Files present in source but missing in target.
        modified: Files present in both but with different content.
        deleted: Files present in target but missing in source.
        common: Files identical in both (informational).
    """

    added: tuple[str, ...] = ()
    modified: tuple[str, ...] = ()
    deleted: tuple[str, ...] = ()
    common: tuple[str, ...] = ()


def compute_diff(
    source: dict[str, FileSnapshot],
    target: dict[str, FileSnapshot],
) -> DiffResult:
    """Compare two content maps and classify every relative path.

    Args:
        source: Content map of the authoritative tree.
        target: Content map of the tree to reconcile.

    Returns:
        A :class:`DiffResult` with sorted, deduplicated path tuples.
    """
    source_paths = set(source)
    target_paths = set(target)

    added = sorted(source_paths - target_paths)
    deleted = sorted(target_paths - source_paths)

    modified: list[str] = []
    common: list[str] = []
    for path in sorted(source_paths & target_paths):
        same = _content_equal(source[path], target[path])
        (common if same else modified).append(path)

    return DiffResult(
        added=tuple(added),
        modified=tuple(modified),
        deleted=tuple(deleted),
        common=tuple(common),
    )


def _content_equal(a: FileSnapshot, b: FileSnapshot) -> bool:
    """Compare two files by size fast-path, then content digest."""
    if a.size != b.size:
        return False
    return a.digest == b.digest
