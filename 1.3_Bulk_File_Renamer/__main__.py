"""Command-line interface for the bulk file renamer / organizer.

Security notes (OWASP):
- File paths and names are untrusted input and are never rendered as
  rich markup (console runs with ``markup=False``; colour is limited to
  trusted labels via ``Text`` styles).
- Both subcommands are non-destructive by default (``--dry-run``);
  organizer renaming/moving never silently overwrites anything.
- No rule input is ever evaluated as code.

Usage:
    python __main__.py organize --source <dir> --target <dir> [-r RULES.json] [--dry-run] [--json]
    python __main__.py rename --dir <dir> --pattern 'IMG_{n:04d}' [--ext jpg png] [--overwrite] [--dry-run] [--json]
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

__version__ = "0.1.0"
from organizer import OrganizeError, organize
from rename import RenameError, rename
from rules import RuleError, build_rules

try:  # pragma: no cover - environmental
    from rich.console import Console
    from rich.text import Text

    _console = Console(highlight=False, soft_wrap=True, markup=False)
    _HAS_RICH = True
except ImportError:  # rich absent -> plain text fallback
    _console = None
    _HAS_RICH = False


def build_parser() -> argparse.ArgumentParser:
    """Construct the CLI argument parser."""
    parser = argparse.ArgumentParser(
        prog="1.3_Bulk_File_Renamer",
        description="Organize files into folders by metadata rules, and "
        "bulk-rename files — safely, with dry-run support.",
    )
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    sub = parser.add_subparsers(dest="command", required=True)

    org = sub.add_parser("organize", help="Move files into rule-driven folders")
    org.add_argument("--source", required=True, type=Path, help="Directory whose files are arranged.")
    org.add_argument("--target", required=True, type=Path, help="Destination root.")
    org.add_argument("--rules", required=True, type=Path, help="Path to rules JSON file.")
    org.add_argument("--dry-run", action="store_true", help="Preview moves without changing anything.")
    org.add_argument("--max-children", type=int, default=0, help="Optional cap on files per folder.")
    org.add_argument("--json", action="store_true", help="Emit machine-readable JSON.")

    ren = sub.add_parser("rename", help="Bulk rename files within a directory")
    ren.add_argument("--dir", required=True, type=Path, help="Directory containing files to rename.")
    ren.add_argument("--pattern", required=True, help="Rename pattern, e.g. 'IMG_{n:04d}'.")
    ren.add_argument("--ext", nargs="*", default=(), help="Only rename these extensions (e.g. jpg png).")
    ren.add_argument("--overwrite", action="store_true", help="Allow clobbering existing files.")
    ren.add_argument("--dry-run", action="store_true", help="Preview renames without changing anything.")
    ren.add_argument("--json", action="store_true", help="Emit machine-readable JSON.")

    return parser


def main(argv: list[str] | None = None) -> int:
    """Run the CLI and return a process exit code."""
    args = build_parser().parse_args(argv)

    try:
        if args.command == "organize":
            return _cmd_organize(args)
        return _cmd_rename(args)
    except (OrganizeError, RenameError, RuleError) as exc:
        _abort(str(exc))
        return 2
    except OSError as exc:
        _abort(str(exc))
        return 2


# --------------------------------------------------------------------------
# commands
# --------------------------------------------------------------------------


def _cmd_organize(args: argparse.Namespace) -> int:
    """Execute or preview the organize command."""
    rules = _load_rules(args.rules)
    outcome = organize(
        source_root=args.source,
        target_root=args.target,
        rules=rules,
        dry_run=args.dry_run,
        max_children=args.max_children or 0,
    )

    if args.json:
        print(json.dumps({
            "dry_run": outcome.dry_run,
            "moved": [[str(s), str(d)] for s, d in outcome.moved],
            "skipped": [[str(p), r] for p, r in outcome.skipped],
        }, indent=2))
        return 0

    _panel(f"Organize ({'dry-run preview' if outcome.dry_run else 'applied'})")
    for src, dst in outcome.moved:
        _row("move", "bold green", str(src) + "  ->  " + str(dst))
    for path, reason in outcome.skipped:
        _row("skip", "yellow", f"{path}  ({reason})")
    _line("summary", "cyan", f"{len(outcome.moved)} moved, {len(outcome.skipped)} skipped")
    return 0


def _cmd_rename(args: argparse.Namespace) -> int:
    """Execute or preview the rename command."""
    outcome = rename(
        directory=args.dir,
        template=args.pattern,
        extensions=tuple(args.ext),
        overwrite=args.overwrite,
        dry_run=args.dry_run,
    )

    if args.json:
        print(json.dumps({
            "dry_run": outcome.dry_run,
            "renamed": [[s, d] for s, d in outcome.renamed],
        }, indent=2))
        return 0

    _panel(f"Rename ({'dry-run preview' if outcome.dry_run else 'applied'})")
    for src, dst in outcome.renamed:
        _row("rename", "bold green", f"{src}  ->  {dst}")
    _line("summary", "cyan", f"{len(outcome.renamed)} renamed")
    return 0


def _load_rules(path: Path) -> list:
    """Load and validate a rules JSON file."""
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise RuleError(f"Cannot read rules file {path}: {exc}") from exc

    if not isinstance(raw, dict) or "rules" not in raw:
        raise RuleError("Rules file must contain a top-level 'rules' object")
    rules = raw.get("rules")
    if rules is None:
        rules = {}
    if not isinstance(rules, dict):
        raise RuleError("'rules' must be an object of rule-name -> spec")
    default = raw.get("default", "")
    return build_rules(rules, default)


# --------------------------------------------------------------------------
# output helpers (rich with plain-text fallback)
# --------------------------------------------------------------------------


def _panel(title: str) -> None:
    if _HAS_RICH:
        _console.print(Text(title, style="bold cyan"))
    else:
        print(f"== {title} ==")


def _row(label: str, style: str, body: str) -> None:
    """Print a label + a body where the body stays inert plain data."""
    if _HAS_RICH:
        _console.print(Text.assemble(("  ", None), (label, style), ("  ", None), body))
    else:
        print(f"  {label}  {body}")


def _line(label: str, style: str, detail: str) -> None:
    if _HAS_RICH:
        _console.print(Text.assemble(("  ", None), (label, style), ("  ", None), detail))
    else:
        print(f"  {label}  {detail}")


def _abort(message: str) -> None:
    print(f"1.3_Bulk_File_Renamer: error: {message}", file=sys.stderr)


if __name__ == "__main__":
    raise SystemExit(main())
