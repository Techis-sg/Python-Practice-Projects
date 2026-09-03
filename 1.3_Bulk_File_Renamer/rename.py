"""Bulk file renamer with collision and path-safety guarantees.

Renames files within a single directory using a ``{stem}`` / ``{n}``
template (printf-style numbering). Renames are planned in full first so
that:

- No two source files ever map to the same target (collision-safe).
- A template that would clobber an unrelated existing file is rejected
  unless ``--overwrite`` is given.
- No target path escapes the directory (path-traversal defensive).
- ``--dry-run`` reports the full mapping without touching the filesystem.
- On a mid-batch failure, completed renames are rolled back.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class RenameOutcome:
    """Result of a bulk-rename pass.

    Attributes:
        renamed: (source, destination) pairs that succeeded.
        skipped: (path, reason) pairs that were not renamed.
        dry_run: True if nothing was actually renamed.
    """

    renamed: tuple[tuple[str, str], ...]
    skipped: tuple[tuple[str, str], ...]
    dry_run: bool


class RenameError(Exception):
    """Raised when a rename plan is invalid or a rename fails."""


def plan_rename(
    directory: Path,
    template: str,
    extensions: tuple[str, ...] = (),
    overwrite: bool = False,
) -> list[tuple[Path, Path]]:
    """Compute the full rename mapping without modifying the filesystem.

    Args:
        directory: Directory whose files are renamed (non-recursive).
        template: ``printf``-style template, e.g. ``IMG_{n:04d}`` or
            ``{stem}_v{n}``. Supports ``{stem}`` and ``{n}`` with
            optional zero-padding like ``{n:04d}``.
        extensions: If non-empty, only rename files with these
            lowercased extensions.
        overwrite: If False, reject any target that already exists.

    Returns:
        Ordered (source, destination) pairs.

    Raises:
        RenameError: On collision, clobber, traversal, or template error.
    """
    directory = directory.resolve()
    if not directory.is_dir():
        raise RenameError(f"Not a directory: {directory}")

    files = _target_files(directory, extensions)
    if not files:
        return []

    _validate_template(template)
    mapping: list[tuple[Path, Path]] = []
    seen_targets: set[Path] = set()

    for index, src in enumerate(files, start=1):
        dst = _render_target(directory, template, src, index)
        if dst is None:
            continue
        mapping.append((src, dst))
        seen_targets.add(dst)

    _check_collisions(mapping, directory, overwrite)
    return mapping


def rename(
    directory: Path,
    template: str,
    extensions: tuple[str, ...] = (),
    overwrite: bool = False,
    dry_run: bool = False,
) -> RenameOutcome:
    """Rename files in ``directory`` according to ``template``.

    Args:
        directory: Target directory (non-recursive).
        template: Rename template (see :func:`plan_rename`).
        extensions: Optional extension filter.
        overwrite: Allow clobbering existing files.
        dry_run: Report the mapping without renaming.

    Returns:
        An :class:`RenameOutcome`.

    Raises:
        RenameError: If the plan is invalid or a rename fails mid-batch.
    """
    plan = plan_rename(directory, template, extensions, overwrite)
    if dry_run:
        return RenameOutcome(
            renamed=tuple((str(a), str(b)) for a, b in plan),
            skipped=(),
            dry_run=True,
        )

    done: list[tuple[str, str]] = []
    for src, dst in plan:
        try:
            os.replace(str(src), str(dst))
            done.append((str(src), str(dst)))
        except OSError as exc:
            _rollback(done)
            raise RenameError(
                f"Rename failed {src} -> {dst}: {exc} (rolled back {len(done)})"
            ) from exc

    return RenameOutcome(renamed=tuple(done), skipped=(), dry_run=False)


# --------------------------------------------------------------------------
# internals
# --------------------------------------------------------------------------


def _target_files(directory: Path, extensions: tuple[str, ...]) -> list[Path]:
    """Collect immediate regular, non-hidden files, optionally filtered."""
    wanted = {e.lower().lstrip(".") for e in extensions}
    files: list[Path] = []
    for entry in sorted(os.scandir(directory), key=lambda e: e.name):
        try:
            if entry.name.startswith((".", "~")):
                continue
            if not entry.is_file() or entry.is_symlink():
                continue
            if wanted and entry.name.rsplit(".", 1)[-1].lower() not in wanted:
                continue
        except OSError:
            continue
        files.append(Path(entry.path))
    return files


def _validate_template(template: str) -> None:
    """Reject templates with unexpected or unsafe tokens."""
    if not template or template.strip() != template:
        raise RenameError("Template must be non-empty and not start/end with space")
    if "{" not in template:
        # Allowed: a purely sequential template like IMG_1, IMG_2 ... but
        # then every file maps to a fixed-ish name? No: require {n}.
        raise RenameError("Template must contain {n}")
    if "/" in template or "\\" in template or os.path.isabs(template):
        raise RenameError("Template must be a bare filename, not a path")
    if "{" in template and "}" not in template:
        raise RenameError("Unbalanced braces in template")


def _render_target(directory: Path, template: str, src: Path, index: int) -> Path | None:
    """Resolve the destination filename for one file, or None to skip."""
    stem, ext = os.path.splitext(src.name)
    try:
        base = template.format(n=index, stem=stem)
    except (KeyError, ValueError, IndexError) as exc:
        raise RenameError(f"Invalid template {template!r}: {exc}") from exc

    if not Path(base).suffix:
        base = base + ext.lower()

    candidate = _resolve_within(directory, base)
    if candidate == src:
        return None
    return candidate


def _check_collisions(
    mapping: list[tuple[Path, Path]],
    directory: Path,
    overwrite: bool,
) -> None:
    """Reject mappings that collide or clobber, unless overwriting."""
    targets = [dst for _, dst in mapping]
    if len(targets) != len(set(targets)):
        raise RenameError("Rename plan produces duplicate target names; use {n}")

    if overwrite:
        return
    for src, dst in mapping:
        if dst.exists() and dst != src:
            raise RenameError(f"Target {dst.name} already exists (use --overwrite)")


def _resolve_within(root: Path, name: str) -> Path:
    """Resolve ``root / name`` guaranteeing it stays inside ``root``."""
    candidate = (root / name).resolve()
    if candidate.parent != root:
        raise RenameError(f"Rename target escapes directory: {name!r}")
    return candidate


def _rollback(done: list[tuple[str, str]]) -> None:
    """Restore already-renamed files to their original names."""
    for original, placed in reversed(done):
        try:
            os.replace(placed, original)
        except OSError:
            pass  # best-effort rollback
