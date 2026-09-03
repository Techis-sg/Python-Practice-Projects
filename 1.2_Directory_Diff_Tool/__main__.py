"""Man-in-the-middle-safe CLI for the directory diff/sync tool.

Usage:
    python __main__.py diff  --source <dir> --target <dir> [--json]
    python __main__.py sync  --source <dir> --target <dir> [--dry-run] [--delete] [--json]

The sync command is non-destructive by default: it only reports (or
performs) copies. Deletion requires an explicit ``--delete`` flag.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

__version__ = "0.1.0"
from diff import DiffResult, compute_diff
from index import ScanError, index_tree
from sync import SyncError, sync_tree

# rich is a display nicety; absent it, plain text still works.
try:  # pragma: no cover - environmental
    from rich.console import Console
    from rich.text import Text

    # markup=False: file paths are untrusted input and must never be
    # interpreted as rich markup (OWASP A03 - render/format injection).
    # Colour is applied only to static labels via explicit Text styles.
    _console = Console(highlight=False, soft_wrap=True, markup=False)
    _HAS_RICH = True
except ImportError:  # rich not installed -> degrade to stdout text.
    _console = None
    _HAS_RICH = False


def build_parser() -> argparse.ArgumentParser:
    """Construct the CLI argument parser with diff/sync subcommands."""
    parser = argparse.ArgumentParser(
        prog="1.2_Directory_Diff_Tool",
        description="Compare two directory trees by content hash and "
        "optionally reconcile them (new/modified/deleted).",
    )
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")

    sub = parser.add_subparsers(dest="command", required=True)

    for name in ("diff", "sync"):
        sp = sub.add_parser(name, help=f"{name} two directory trees")
        sp.add_argument("--source", required=True, type=Path, help="Authoritative source directory.")
        sp.add_argument("--target", required=True, type=Path, help="Directory to compare/reconcile.")
        sp.add_argument("--json", action="store_true", help="Emit machine-readable JSON.")
        if name == "sync":
            sp.add_argument("--dry-run", action="store_true", help="Report actions without changing files.")
            sp.add_argument("--delete", action="store_true", help="Allow deleting files missing from source.")

    return parser


def main(argv: list[str] | None = None) -> int:
    """Run the CLI and return a process exit code."""
    args = build_parser().parse_args(argv)

    try:
        source = index_tree(args.source)
        target = index_tree(args.target)
    except ScanError as exc:
        _abort(str(exc))
        return 2

    diff = compute_diff(source, target)

    if args.command == "diff":
        return _print_diff(args, diff)

    return _run_sync(args, diff)


def _run_sync(args: argparse.Namespace, diff: DiffResult) -> int:
    """Execute or preview the sync, then print the outcome."""
    try:
        outcome = sync_tree(
            source_root=args.source,
            target_root=args.target,
            diff=diff,
            dry_run=args.dry_run,
            allow_delete=args.delete,
        )
    except SyncError as exc:
        _abort(str(exc))
        return 2

    if args.json:
        print(json.dumps({
            "mode": "dry-run" if args.dry_run else "apply",
            "delete_enabled": args.delete,
            "copied": list(outcome.copied),
            "deleted": list(outcome.deleted),
        }, indent=2))
        return 0

    _print_sync(outcome, dry_run=args.dry_run, delete_enabled=args.delete)
    return 0


def _print_diff(args: argparse.Namespace, diff: DiffResult) -> int:
    """Render the diff either as JSON or a rich human-readable report."""
    if args.json:
        print(json.dumps({
            "added": list(diff.added),
            "modified": list(diff.modified),
            "deleted": list(diff.deleted),
            "idents": list(diff.common),
            "common_count": len(diff.common),
        }, indent=2))
        return 0

    if not _HAS_RICH:
        return _print_plain_diff(diff)

    _panel("Source -> Target diff")
    _label_chapters("+ added", "green", diff.added)
    _label_chapters("~ modified", "yellow", diff.modified)
    _label_chapters("- deleted", "red", diff.deleted)
    _line("= identical", "blue", f"({len(diff.common)} files)")

    return 0


def _print_sync(outcome, dry_run: bool, delete_enabled: bool) -> None:
    """Render sync actions (rich, falling back to plain text)."""
    mode = "dry-run preview" if dry_run else "applied"
    _panel(f"Sync ({mode})")
    for rel in outcome.copied:
        verb = "would copy" if dry_run else "copied"
        _line(verb, "bold green", rel)
    delete_verb = "would delete" if (dry_run or not delete_enabled) else "deleted"
    for rel in outcome.deleted:
        _line(delete_verb, "bold yellow", rel)
    if not delete_enabled and outcome.deleted:
        _line("WARNING", "red", "deletions skipped (pass --delete to enable)")


# --------------------------------------------------------------------------
# Output helpers
#
# Untrusted file paths are always rendered as inert plain data, never as
# rich markup (OWASP A03 - render/format injection). Color is limited to
# static labels we control, applied via Text style rather than inline
# markup tags.
# --------------------------------------------------------------------------

def _emit(text: Text) -> None:
    if _HAS_RICH:
        _console.print(text)
    else:
        print(text.plain)


def _line(label: str, style: str, detail: str = "") -> None:
    """Print a single coloured label optionally followed by plain detail."""
    if _HAS_RICH:
        _emit(Text.assemble((label, style), "  ", detail))
    else:
        print(f"  {label}  {detail}".strip())


def _label_chapters(label: str, style: str, paths: tuple[str, ...]) -> None:
    """Print a coloured label with its list of (inert) paths beneath it."""
    _line(label, style, f"({len(paths)})" if paths else "(0)")
    if _HAS_RICH:
        for chunk in _paths_chunk(paths):
            _emit(Text("  " + chunk))
    else:
        for p in paths:
            print(f"    {p}")


def _panel(title: str) -> None:
    if _HAS_RICH:
        _emit(Text(title, style="bold cyan"))
    else:
        print(f"== {title} ==")


def _paths_chunk(paths: tuple[str, ...], width: int = 72) -> list[str]:
    """Wrap long path lists to a readable column width."""
    lines: list[str] = []
    current = ""
    for p in paths:
        piece = p if not current else f"{current}  {p}"
        if len(piece) > width:
            lines.append(current)
            current = p
        else:
            current = piece
    if current:
        lines.append(current)
    return lines


def _print_plain_diff(diff: DiffResult) -> int:
    """Fallback plain-text diff output for environments without rich."""
    print("== Source -> Target diff ==")
    for p in diff.added:
        print(f"  + added      {p}")
    for p in diff.modified:
        print(f"  ~ modified   {p}")
    for p in diff.deleted:
        print(f"  - deleted    {p}")
    print(f"  = identical  {len(diff.common)}")
    return 0


def _abort(message: str) -> None:
    """Write an error to stderr (never raised as an unhandled traceback)."""
    print(f"1.2_Directory_Diff_Tool: error: {message}", file=sys.stderr)


if __name__ == "__main__":
    raise SystemExit(main())
