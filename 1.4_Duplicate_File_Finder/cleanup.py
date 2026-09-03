"""Safe removal of duplicate files.

Deletion is an irreversible operation, so this module is deliberately
conservative:

- Deleting is **opt-in** and, by default, runs in a mode where nothing is
  actually removed unless ``do_delete`` is True.
- Every removal path is validated to stay within the scanned root before
  it is touched (OWASP - path traversal).
- The caller supplies exactly which paths to delete; the module never
  decides on its own which copy to keep.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class RemovalOutcome:
    """Result of a removal pass.

    Attributes:
        removed: Relative paths that were successfully deleted.
        skipped: (relative path, reason) pairs that were not deleted.
        dry_run: True if nothing was actually deleted.
        freed_bytes: Total bytes removed or scheduled for removal.
    """

    removed: tuple[str, ...]
    skipped: tuple[tuple[str, str], ...]
    dry_run: bool
    freed_bytes: int


class RemovalError(Exception):
    """Raised when a deletion cannot be completed safely."""


def delete_duplicates(
    root: Path,
    candidates: list[tuple[str, int]],
    do_delete: bool = False,
) -> RemovalOutcome:
    """Delete the given file paths, one per cluster-targeted candidate.

    Args:
        root: The scanned root the files belong to.
        candidates: Pairs of (relative path, size) to potentially delete.
            Sizes are used only to report freed bytes.
        do_delete: If False (default), report what would be removed
            without deleting anything.

    Returns:
        A :class:`RemovalOutcome`.

    Raises:
        RemovalError: On a path that escapes the root or a failed delete.
    """
    root_abs = root.resolve()
    removed: list[str] = []
    skipped: list[tuple[str, str]] = []
    freed = 0

    for rel, size in candidates:
        target = _resolve_within(root_abs, rel)
        if do_delete:
            try:
                target.unlink()
                removed.append(rel)
                freed += size
            except OSError as exc:
                skipped.append((rel, str(exc)))
        else:
            removed.append(rel)
            freed += size

    return RemovalOutcome(
        removed=tuple(removed),
        skipped=tuple(skipped),
        dry_run=not do_delete,
        freed_bytes=freed,
    )


def _resolve_within(root: Path, rel: str) -> Path:
    """Resolve ``root / rel`` and guarantee it stays inside ``root``."""
    candidate = (root / rel).resolve()
    if candidate != root and root not in candidate.parents:
        raise RemovalError(f"Path escapes root: {rel!r}")
    return candidate
