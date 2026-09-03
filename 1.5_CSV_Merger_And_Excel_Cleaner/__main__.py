"""Command-line interface for the CSV/Excel merger & cleaner.

Usage:
    python __main__.py merge file1.csv file2.xlsx --output merged.csv
    python __main__.py merge ./invoices/ --output merged.xlsx --json

Files are read, mapped to a canonical schema, cleaned, and row-bound into
a single output. Provides a per-file stats report in ``--json`` mode.

Security notes (OWASP):
- Data values are untrusted and rendered as inert text (rich markup
  disabled) in the report.
- Input paths are never executed; sheet/cell values are data only.
- Missing or empty source data is filled, never fabricated.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

__version__ = "0.1.0"
from cleaner import clean
from io_reader import Frame, ReadError, read_frame
from merger import merge_frames
from sanitize import neutralize_formulas

try:  # pragma: no cover - environmental
    from rich.console import Console
    from rich.text import Text

    _console = Console(highlight=False, soft_wrap=True, markup=False)
    _HAS_RICH = True
except ImportError:  # rich absent -> plain text fallback
    _console = None
    _HAS_RICH = False

_INPUT_EXTS = {".csv", ".tsv", ".txt", ".xlsx", ".xls"}


def build_parser() -> argparse.ArgumentParser:
    """Construct the CLI argument parser."""
    parser = argparse.ArgumentParser(
        prog="1.5_CSV_Merger_And_Excel_Cleaner",
        description="Merge multiple CSV/Excel files with differing schemas "
        "into one clean, normalized dataset.",
    )
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")

    sub = parser.add_subparsers(dest="command", required=True)
    sp = sub.add_parser("merge", help="Merge files/directories into one output")
    sp.add_argument("inputs", nargs="+", type=Path, help="Files or directories to merge.")
    sp.add_argument("--output", required=True, help="Output path (.csv or .xlsx).")
    sp.add_argument("--column-map", type=Path, help="Optional JSON {canonical: source_column} map.")
    sp.add_argument("--no-dedup", action="store_true", help="Do not drop duplicate rows.")
    sp.add_argument("--fill", default="", help="Value to substitute for missing cells.")
    sp.add_argument("--strict-numeric", action="store_true", help="Make non-numeric numeric cells NaN.")
    sp.add_argument("--json", action="store_true", help="Emit a per-file stats JSON report.")
    return parser


def main(argv: list[str] | None = None) -> int:
    """Run the CLI and return a process exit code."""
    args = build_parser().parse_args(argv)
    try:
        return _cmd_merge(args)
    except (ReadError, ValueError, OSError) as exc:
        _abort(str(exc))
        return 2


def _cmd_merge(args: argparse.Namespace) -> int:
    """Execute the merge command."""
    files = _expand_inputs(args.inputs)
    if not files:
        _abort("No CSV/Excel files found in the given inputs")
        return 2

    column_map = _load_column_map(args.column_map)

    frames: list[Frame] = []
    stats: list[dict] = []
    for path in files:
        frame = read_frame(path, column_map)
        cleaned, stat = clean(
            frame.data,
            fill_value=args.fill,
            drop_duplicates=not args.no_dedup,
            strict_numeric=args.strict_numeric,
        )
        frames.append(Frame(cleaned, path.name, frame.dropped_columns))
        stats.append({
            "source": path.name,
            "rows": len(cleaned),
            "dropped_columns": list(frame.dropped_columns),
            "filled": stat.filled,
            "coerced": stat.coerced,
            "deduped": stat.deduped,
        })

    merged = merge_frames(frames)
    merged, neutralized = neutralize_formulas(merged)
    _write_output(merged, args.output)

    if args.json:
        print(json.dumps({
            "files": stats,
            "output": args.output,
            "total_rows": len(merged),
            "formula_cells_neutralized": neutralized,
        }, indent=2))
        return 0

    _panel(f"Merged {len(files)} file(s)")
    _line("rows", "cyan", str(len(merged)))
    _line("columns", "cyan", ", ".join(str(c) for c in merged.columns))
    _line("output", "green", args.output)
    if neutralized:
        _line("warning", "yellow", f"{neutralized} formula-trigger cell(s) neutralized")
    return 0


# --------------------------------------------------------------------------
# helpers
# --------------------------------------------------------------------------


def _expand_inputs(inputs: list[Path]) -> list[Path]:
    """Resolve a mix of files and directories into a flat, ordered list."""
    files: list[Path] = []
    for item in inputs:
        if item.is_dir():
            files.extend(sorted(p for p in item.rglob("*") if p.is_file() and p.suffix.lower() in _INPUT_EXTS))
        elif item.is_file() and item.suffix.lower() in _INPUT_EXTS:
            files.append(item)
        elif item.is_file():
            raise ReadError(f"Unsupported file type: {item}")
        else:
            raise ReadError(f"Input not found: {item}")
    return files


def _load_column_map(path: Path | None) -> dict[str, str] | None:
    """Load an optional JSON column mapping file."""
    if path is None:
        return None
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise ValueError(f"Cannot read column map {path}: {exc}") from exc
    if not isinstance(data, dict):
        raise ValueError("Column map must be a JSON object")
    return {str(k): str(v) for k, v in data.items()}


def _write_output(frame, output: str) -> None:
    """Write the merged frame to CSV or Excel based on the suffix."""
    out = Path(output)
    out.parent.mkdir(parents=True, exist_ok=True)
    if out.suffix.lower() == ".xlsx":
        try:
            frame.to_excel(out, index=False)
        except ImportError as exc:  # openpyxl missing
            raise ValueError("Writing .xlsx requires openpyxl; install requirements") from exc
    else:
        frame.to_csv(out, index=False)


# --------------------------------------------------------------------------
# output helpers (rich with plain-text fallback)
# --------------------------------------------------------------------------


def _panel(title: str) -> None:
    if _HAS_RICH:
        _console.print(Text(title, style="bold cyan"))
    else:
        print(f"== {title} ==")


def _line(label: str, style: str, detail: str) -> None:
    if _HAS_RICH:
        _console.print(Text.assemble(("  ", None), (label, style), ("  ", None), detail))
    else:
        print(f"  {label}  {detail}")


def _abort(message: str) -> None:
    print(f"1.5_CSV_Merger_And_Excel_Cleaner: error: {message}", file=sys.stderr)


if __name__ == "__main__":
    raise SystemExit(main())
