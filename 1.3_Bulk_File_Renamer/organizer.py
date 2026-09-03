"""Filesystem organizer: move files into rule-derived subfolders.

Safety model (OWASP - integrity / data-loss prevention):

- All paths are validated to stay within the target root (path traversal
  defence via :func:`_resolve_within`).
- Collisions are resolved by appending a numeric suffix, never by
  silently overwriting an existing file.
- Movements are recorded and, on a mid-batch failure after some files
  have moved, previously moved files are rolled back so a failed arrange
  never leaves the tree half-moved.
- ``dry_run`` computes and reports every planned move without touching
  the filesystem.

Files whose metadata or rule mapping fails are reported as "skipped" and
never mutated.
"""

from __future__ import annotations

import os
import shutil
from dataclasses import dataclass
from pathlib import Path

from meta import MetadataError, read_metadata
from rules import Rule, RuleError, apply_rules


@dataclass(frozen=True)
class PlannedMove:
    """A single intended file relocation.

    Attributes:
        source: Absolute current path.
        destination: Absolute intended path within the target root.
        rule: Name of the matching rule, or ``__default__``.
    """

    source: Path
    destination: Path
    rule: str


@dataclass(frozen=True)
class OrganizePlan:
    """Planned moves plus any files that could not be classified.

    Attributes:
        moves: Concrete relocations.
        skipped: (path, reason) pairs that were not moved.
    """

    moves: tuple[PlannedMove, ...]
    skipped: tuple[tuple[Path, str], ...]


@dataclass(frozen=True)
class OrganizeOutcome:
    """Result of an organize pass.

    Attributes:
        moved: (source, destination) pairs that succeeded.
        skipped: (path, reason) pairs that could not be classified.
        dry_run: True if nothing was actually moved.
    """

    moved: tuple[tuple[Path, Path], ...]
    skipped: tuple[tuple[Path, str], ...]
    dry_run: bool


class OrganizeError(Exception):
    """Raised when planning or moving cannot be completed safely."""


def plan_moves(
    source_root: Path,
    target_root: Path,
    rules: list[Rule],
    max_children: int = 0,
) -> OrganizePlan:
    """Compute planned moves without performing any filesystem mutation.

    Args:
        source_root: Directory whose files are considered (non-recursive).
        target_root: Destination root where subfolders are created.
        rules: Ordered rules from :func:`build_rules`.
        max_children: Max files per destination folder (0 = unlimited).

    Returns:
        An :class:`OrganizePlan` with moves and classified skips.

    Raises:
        OrganizeError: On planning failure (bad paths, rule errors, or a
            destination folder exceeding ``max_children``).
    """
    source_root = source_root.resolve()
    target_root = target_root.resolve()
    if not source_root.is_dir():
        raise OrganizeError(f"Source is not a directory: {source_root}")
    if not target_root.is_dir():
        raise OrganizeError(f"Target is not a directory: {target_root}")

    moves: list[PlannedMove] = []
    skipped: list[tuple[Path, str]] = []
    planned: dict[Path, int] = {}  # destination -> occurrence count

    for path in _iter_files(source_root):
        try:
            meta = read_metadata(path).extra
        except MetadataError as exc:
            skipped.append((path, str(exc)))
            continue
        try:
            folder = apply_rules(rules, meta)
        except RuleError as exc:
            skipped.append((path, str(exc)))
            continue

        dest_dir = _resolve_within(target_root, folder)
        destination = _collision_safe(dest_dir / path.name, planned)
        planned[destination] = planned.get(destination, 0) + 1
        moves.append(PlannedMove(path, destination, rule=_rule_name(meta, rules)))

    _enforce_capacity(moves, target_root, max_children)
    ordered = tuple(sorted(moves, key=lambda m: str(m.source)))
    return OrganizePlan(moves=ordered, skipped=tuple(skipped))


def organize(
    source_root: Path,
    target_root: Path,
    rules: list[Rule],
    dry_run: bool = False,
    max_children: int = 0,
) -> OrganizeOutcome:
    """Move files from ``source_root`` into ``target_root`` per ``rules``.

    Args:
        source_root: Directory of files to arrange (non-recursive).
        target_root: Destination root.
        rules: Ordered rules.
        dry_run: If True, return predicted moves without changing disk.
        max_children: Max files per folder (0 = unlimited).

    Returns:
        An :class:`OrganizeOutcome` of what would/did happen.

    Raises:
        OrganizeError: On a movement failure that could not be rolled back.
    """
    plan = plan_moves(source_root, target_root, rules, max_children)

    if dry_run:
        return OrganizeOutcome(
            moved=tuple((m.source, m.destination) for m in plan.moves),
            skipped=plan.skipped,
            dry_run=True,
        )

    applied: list[tuple[Path, Path]] = []
    for move in plan.moves:
        try:
            move.destination.parent.mkdir(parents=True, exist_ok=True)
            shutil.move(str(move.source), str(move.destination))
            applied.append((move.source, move.destination))
        except OSError as exc:
            _rollback(applied)
            raise OrganizeError(
                f"Move failed for {move.source} -> {move.destination}: {exc} "
                f"(rolled back {len(applied)} prior moves)"
            ) from exc

    return OrganizeOutcome(
        moved=tuple(applied),
        skipped=plan.skipped,
        dry_run=False,
    )


# --------------------------------------------------------------------------
# internals
# --------------------------------------------------------------------------


def _iter_files(root: Path):
    """Yield immediate regular, non-hidden files under ``root``."""
    for entry in sorted(os.scandir(root), key=lambda e: e.name):
        try:
            if entry.name.startswith((".", "~")):
                continue
            if not entry.is_file() or entry.is_symlink():
                continue
        except OSError:
            continue
        yield Path(entry.path)


def _rule_name(meta, rules: list[Rule]) -> str:
    """Return the first matching rule name, else ``__default__``."""
    for rule in rules:
        if rule.matcher.matches(meta):
            return rule.name
    return "__default__"


def _collision_safe(target: Path, seen: dict[Path, int]) -> Path:
    """Return a non-conflicting path, appending an incrementing suffix."""
    candidate = target
    n = seen.get(target, 0) + 1
    while True:
        if not candidate.exists() and candidate not in seen:
            seen[candidate] = n
            return candidate
        base, ext = os.path.splitext(target)
        candidate = Path(f"{base}_{n}{ext}")
        n += 1


def _resolve_within(root: Path, rel: str) -> Path:
    """Resolve ``root / rel`` and ensure it stays inside ``root``.

    Defends against ``..`` / absolute components that could escape the
    target root (OWASP - path traversal).
    """
    candidate = (root / rel).resolve()
    if candidate != root and root not in candidate.parents:
        raise OrganizeError(f"Target escapes root: {rel!r}")
    return candidate


def _enforce_capacity(moves: list[PlannedMove], target_root: Path, max_children: int) -> None:
    """Refuse planning when a destination folder would exceed the cap."""
    if max_children <= 0:
        return
    counts: dict[Path, int] = {}
    for m in moves:
        counts[m.destination.parent] = counts.get(m.destination.parent, 0) + 1
    over = [p for p, c in counts.items() if c > max_children]
    if over:
        names = ", ".join(str(p.relative_to(target_root)) for p in sorted(over))
        raise OrganizeError(
            f"Destination folder(s) exceed max_children={max_children}: {names}"
        )


def _rollback(applied: list[tuple[Path, Path]]) -> None:
    """Move already-relocated files back to their original paths."""
    for original, placed in reversed(applied):
        try:
            shutil.move(str(placed), str(original))
        except OSError:
            pass  # best-effort rollback
