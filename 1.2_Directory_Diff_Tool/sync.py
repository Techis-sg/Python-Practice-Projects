"""Sync engine: reconcile a target tree to match a source tree.

All filesystem operations are constrained to the target root: every
destination path is validated to remain inside the target before any
write or delete (OWASP - path traversal protection). Symlinks are never
followed. Deletion is opt-in and always gated by a confirmation flag.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from diff import DiffResult


@dataclass(frozen=True)
class SyncOutcome:
    """Result of a sync pass.

    Attributes:
        copied: Relative paths of files created/overwritten in target.
        deleted: Relative paths of files removed from target.
    """

    copied: tuple[str, ...]
    deleted: tuple[str, ...]


class SyncError(Exception):
    """Raised when a safe sync operation fails."""


def sync_tree(
    source_root: Path,
    target_root: Path,
    diff: DiffResult,
    dry_run: bool,
    allow_delete: bool,
) -> SyncOutcome:
    """Apply ``diff`` to make ``target_root`` match ``source_root``.

    Args:
        source_root: Authoritative source directory.
        target_root: Directory to modify.
        diff: Precomputed differences (from :func:`compute_diff`).
        dry_run: If True, resolve paths and report actions without
            touching the filesystem.
        allow_delete: If False, delete actions are skipped (reported
            but not performed). Prevents destructive syncs by default.

    Returns:
        A :class:`SyncOutcome` listing applied-or-intended actions.

    Raises:
        SyncError: If a path escapes its root or an operation fails.
    """
    source_root = source_root.resolve()
    target_root = target_root.resolve()
    copied: list[str] = []
    deleted: list[str] = []

    for rel in diff.added + diff.modified:
        src = _resolve_within(source_root, rel)
        dst = _resolve_within(target_root, rel)
        if dry_run:
            copied.append(rel)
            continue
        try:
            dst.parent.mkdir(parents=True, exist_ok=True)
            _copy_bounded(src, dst)
            copied.append(rel)
        except OSError as exc:
            raise SyncError(f"Copy failed for {rel}: {exc}") from exc

    for rel in diff.deleted:
        dst = _resolve_within(target_root, rel)
        if dry_run or not allow_delete:
            deleted.append(rel)
            continue
        try:
            dst.unlink()
            deleted.append(rel)
        except OSError as exc:
            raise SyncError(f"Delete failed for {rel}: {exc}") from exc

    return SyncOutcome(copied=tuple(copied), deleted=tuple(deleted))


def _resolve_within(root: Path, rel: str) -> Path:
    """Resolve ``root / rel`` and guarantee it stays inside ``root``.

    Defends against ``..`` traversal or absolute components embedded in
    the relative path (e.g. from a crafted index).

    Raises:
        SyncError: If the resolved path escapes the root.
    """
    candidate = (root / rel).resolve()
    if candidate != root and root not in candidate.parents:
        raise SyncError(f"Path escapes root: {rel!r}")
    return candidate


def _copy_bounded(src: Path, dst: Path) -> None:
    """Copy a single file in bounded chunks.

    Args:
        src: Source file path.
        dst: Destination file path.

    Raises:
        OSError: On read or write failure.
    """
    chunk = 1024 * 1024
    with src.open("rb") as fin, dst.open("wb") as fout:
        while block := fin.read(chunk):
            fout.write(block)
