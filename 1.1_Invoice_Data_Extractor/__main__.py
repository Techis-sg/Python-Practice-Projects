"""Command-line interface for the invoice extractor.

Usage:
    python __main__.py <input_path> [-o output.csv]

Accepts a single file or a directory of invoices and writes a CSV
report of all extracted records.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

__version__ = "0.1.0"
from export import export_invoices
from extract import InvoiceExtractor

_SUPPORTED_EXTENSIONS = {".pdf", ".png", ".jpg", ".jpeg", ".tiff", ".tif"}


def build_parser() -> argparse.ArgumentParser:
    """Construct the CLI argument parser."""
    parser = argparse.ArgumentParser(
        prog="1.1_Invoice_Data_Extractor",
        description="Extract vendor, amount, date, and line items from "
        "invoices (PDF or image) into structured CSV.",
    )
    parser.add_argument(
        "input",
        help="Invoice file, or a directory of invoices to batch process.",
    )
    parser.add_argument(
        "-o",
        "--output",
        default=None,
        help="Output CSV path. Defaults to <input>_extracted.csv.",
    )
    parser.add_argument(
        "-v",
        "--version",
        action="version",
        version=f"%(prog)s {__version__}",
    )
    return parser


def _resolve_inputs(arg: str) -> list[Path]:
    """Validate the input path and expand a directory into a file list."""
    path = Path(arg)
    if path.is_file():
        return [path]
    if path.is_dir():
        files = sorted(
            p for p in path.rglob("*")
            if p.is_file() and p.suffix.lower() in _SUPPORTED_EXTENSIONS
        )
        if not files:
            raise ValueError(f"No supported invoice files found in: {path}")
        return files
    raise FileNotFoundError(f"Input path not found: {path}")


def _default_output(input_arg: str) -> Path:
    """Derive a sensible output filename from the input argument."""
    return Path(f"{Path(input_arg).stem}_extracted.csv")


def main(argv: list[str] | None = None) -> int:
    """Run the CLI and return a process exit code."""
    args = build_parser().parse_args(argv)
    output = Path(args.output) if args.output else _default_output(args.input)

    try:
        inputs = _resolve_inputs(args.input)
    except (ValueError, FileNotFoundError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2

    extractor = InvoiceExtractor()
    invoices = []
    failures: list[tuple[str, str]] = []

    for path in inputs:
        try:
            invoices.append(extractor.extract(path))
        except (ValueError, FileNotFoundError) as exc:
            failures.append((str(path), str(exc)))

    export_invoices(invoices, output)
    print(f"Processed {len(invoices)} invoice(s) -> {output}")

    if failures:
        print(f"{len(failures)} file(s) failed:", file=sys.stderr)
        for name, reason in failures:
            print(f"  - {name}: {reason}", file=sys.stderr)

    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
