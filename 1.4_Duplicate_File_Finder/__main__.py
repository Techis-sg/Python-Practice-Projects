"""Command-line interface for the duplicate file finder.

Usage:
    python __main__.py scan <dir> [--json]
    python __main__.py scan <dir> --delete --yes [--dry-run] [--json]

Security notes (OWASP):
- File paths are untrusted and rendered as inert data (markup disabled).
- Deletion is never implicit: it requires both ``--delete`` and ``--yes``
  and defaults to a dry-run preview. Every removed path is validated to
  remain within the scanned root.
- ``--keep <relpath>`` preserves a specific copy from deletion.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

__version__ = "0.1.0"
from cleanup import RemovalError, delete_duplicates
from finder import DuplicateReport, find_duplicates
from scan import ScanError, scan_tree

try:  # pragma: no cover - environmental
    from rich.console import Console
    from rich.text import Text

    _console = Console(highlight=False, soft_wrap=True, markup=False)
    _HAS_RICH = True
except ImportError:  # rich absent -> plain-text fallback
    _console = None
    _HAS_RICH = False


def build_parser() -> argparse.ArgumentParser:
    """Construct the CLI argument parser."""
    parser = argparse.ArgumentParser(
        prog="1.4_Duplicate_File_Finder",
        description="Find duplicate files by content hash and safely "
        "reclaim the duplicated storage.",
    )
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")

    sub = parser.add_subparsers(dest="command", required=True)
    sp = sub.add_parser("scan", help="Scan a directory for duplicate files")
    sp.add_argument("dir", type=Path, help="Directory to scan.")
    sp.add_argument("--json", action="store_true", help="Emit machine-readable JSON.")
    sp.add_argument("--include-hidden", action="store_true", help="Scan dot-/tilde-prefixed files.")
    sp.add_argument("--min-size", type=int, default=0, help="Ignore files smaller than this many bytes.")
    sp.add_argument(
        "--delete", action="store_true",
        help="Delete all but one copy of each duplicate (requires --yes).",
    )
    sp.add_argument(
        "--yes", action="store_true",
        help="Confirm deletion (required for an actual delete).",
    )
    sp.add_argument(
        "--dry-run", action="store_true",
        help="With --delete, preview removals without changing anything.",
    )
    sp.add_argument(
        "--keep", action="append", default=[],
        help="Relative path to preserve from deletion (repeatable).",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    """Run the CLI and return a process exit code."""
    args = build_parser().parse_args(argv)

    try:
        return _cmd_scan(args)
    except (ScanError, RemovalError) as exc:
        _abort(str(exc))
        return 2
    except OSError as exc:
        _abort(str(exc))
        return 2


def _cmd_scan(args: argparse.Namespace) -> int:
    """Execute the scan command."""
    result = scan_tree(
        root=args.dir,
        include_hidden=args.include_hidden,
        min_size=args.min_size,
    )
    report = find_duplicates(result.files)

    if args.delete and not args.dry_run and not args.yes:
        _abort("--delete requires --yes to confirm actual deletion (or add --dry-run to preview)")
        return 2

    if args.delete:
        return _run_deletion(args, report)

    return _print_report(args, report)


def _choose_deletions(report: DuplicateReport, keep: list[str]) -> list[tuple[str, int]]:
    """Pick files to delete, never deleting a path listed in ``keep``.

    For each cluster: every path explicitly listed in ``keep`` is always
    preserved; among the remaining (non-kept) paths, one copy is retained
    and the rest become deletion candidates. This guarantees a kept file
    can never be removed.
    """
    keep_set = set(keep)
    candidates: list[tuple[str, int]] = []
    for cluster in report.clusters:
        non_kept = [p for p in cluster.paths if p not in keep_set]
        if non_kept:
            for path in non_kept[1:]:  # keep the first non-kept copy
                candidates.append((path, cluster.size))
    return candidates


def _run_deletion(args: argparse.Namespace, report: DuplicateReport) -> int:
    """Apply (or preview) deletion of duplicate copies."""
    candidates = _choose_deletions(report, args.keep)
    outcome = delete_duplicates(
        root=args.dir,
        candidates=candidates,
        do_delete=not args.dry_run,
    )

    if args.json:
        print(json.dumps({
            "dry_run": outcome.dry_run,
            "removed": list(outcome.removed),
            "skipped": [[p, r] for p, r in outcome.skipped],
            "freed_bytes": outcome.freed_bytes,
        }, indent=2))
        return 0

    mode = "dry-run preview" if outcome.dry_run else "deleted"
    _panel(f"Remove duplicates ({mode})")
    for rel in outcome.removed:
        verb = "would remove" if outcome.dry_run else "removed"
        _row(verb, "bold yellow" if outcome.dry_run else "bold red", rel)
    for path, reason in outcome.skipped:
        _row("skipped", "cyan", f"{path}  ({reason})")
    _line("freed", "green", _human_bytes(outcome.freed_bytes))
    return 0


def _print_report(args: argparse.Namespace, report: DuplicateReport) -> int:
    """Render the duplicate report (JSON or rich/plain)."""
    if args.json:
        print(json.dumps({
            "reclaimable_bytes": report.reclaimable_bytes,
            "clusters": [
                {
                    "digest": c.digest,
                    "size": c.size,
                    "paths": list(c.paths),
                    "reclaimable": c.reclaimable,
                }
                for c in report.clusters
            ],
        }, indent=2))
        return 0

    _panel(f"Duplicate scan ({args.dir})")
    if not report.clusters:
        _line("result", "green", "no duplicates found")
        return 0
    _line("found", "cyan", f"{report.counted_files} files in {len(report.clusters)} duplicate groups")
    for cluster in report.clusters:
        _line("group", "magenta", f"{cluster.digest[:12]}  ({_human_bytes(cluster.size)} x {len(cluster.paths)} = reclaim {_human_bytes(cluster.reclaimable)})")
        for path in cluster.paths:
            _row("  ", None, path)
    _line("reclaimable", "green", _human_bytes(report.reclaimable_bytes))
    return 0


# --------------------------------------------------------------------------
# output helpers (rich with plain-text fallback)
# --------------------------------------------------------------------------


def _panel(title: str) -> None:
    if _HAS_RICH:
        _console.print(Text(title, style="bold cyan"))
    else:
        print(f"== {title} ==")


def _row(label: str, style: str | None, body: str) -> None:
    """Print a label + a body where the body stays inert plain data."""
    if _HAS_RICH:
        if style:
            _console.print(Text.assemble(("  ", None), (label, style), ("  ", None), body))
        else:
            _console.print(Text("  " + body))
    else:
        print(f"  {label}  {body}" if label.strip() else "  " + body)


def _line(label: str, style: str, detail: str) -> None:
    if _HAS_RICH:
        _console.print(Text.assemble(("  ", None), (label, style), ("  ", None), detail))
    else:
        print(f"  {label}  {detail}")


def _human_bytes(n: int) -> str:
    """Format a byte count as a compact human-readable string."""
    for unit in ("B", "KiB", "MiB", "GiB", "TiB"):
        if abs(n) < 1024.0:
            return f"{n:.0f} {unit}" if unit == "B" else f"{n:.1f} {unit}"
        n /= 1024.0
    return f"{n:.1f} PiB"


def _abort(message: str) -> None:
    print(f"1.4_Duplicate_File_Finder: error: {message}", file=sys.stderr)


if __name__ == "__main__":
    raise SystemExit(main())
