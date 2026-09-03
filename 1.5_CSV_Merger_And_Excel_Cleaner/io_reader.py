"""Unified reading of CSV and Excel files into a common :class:`Frame`.

Before any merging, each source file is mapped from its own column names
to a canonical schema. This is the normalisation boundary: two vendor
files naming the same field differently (e.g. ``Cust Name`` vs
``customer_name``) are reconciled here so downstream logic only ever
sees canonical columns.

CSV encodings are detected from a BOM or, failing that, are assumed
UTF-8. CSV dialect (separator) is sniffed to handle fields containing
the separator inside quotes.
"""

from __future__ import annotations

import csv
from dataclasses import dataclass
from pathlib import Path

import pandas as pd

# Canonical -> source column-name synonyms (lowercased + normalized key).
_ALIASES: dict[str, tuple[str, ...]] = {
    "customer_id": ("customer id", "cust id", "customerid", "id"),
    "customer_name": ("customer name", "cust name", "name", "company"),
    "date": ("date", "invoice date", "order date", "transaction date", "created"),
    "amount": ("total", "amount due", "total amount", "revenue", "price"),
    "status": ("order status", "state", "stage"),
}


@dataclass(frozen=True)
class Frame:
    """A normalized data frame plus provenance.

    Attributes:
        data: :class:`pandas.DataFrame` with canonical columns.
        source: Original file path (for provenance in reports).
        dropped_columns: Source columns that had no canonical mapping.
    """

    data: pd.DataFrame
    source: str
    dropped_columns: tuple[str, ...]


class ReadError(Exception):
    """Raised when a source file cannot be parsed safely."""


def read_frame(path: Path, column_map: dict[str, str] | None = None) -> Frame:
    """Load a CSV or Excel file and map columns to a canonical schema.

    Args:
        path: Path to a ``.csv``/``.tsv``/``.xlsx``/``.xls`` file.
        column_map: Optional explicit ``{canonical: source_column}`` map.
            If omitted, built-in synonyms are used.

    Returns:
        A :class:`Frame` with canonical columns.

    Raises:
        ReadError: If the file type is unsupported or parsing fails.
    """
    raw = _read_frame(path)
    mapped, dropped = _map_columns(raw, column_map)
    return Frame(mapped, str(path), dropped)


def _read_frame(path: Path) -> pd.DataFrame:
    """Dispatch to the CSV or Excel reader by file extension."""
    suffix = path.suffix.lower()
    if suffix in {".xlsx", ".xls"}:
        return _read_excel(path)
    if suffix in {".csv", ".tsv", ".txt"}:
        return _read_csv(path, suffix)
    raise ReadError(f"Unsupported file type {suffix!r} for {path}")


def _read_csv(path: Path, suffix: str) -> pd.DataFrame:
    """Read a CSV/TSV with encoding detection and dialect sniffing."""
    encoding = _detect_encoding(path)
    separator = "\t" if suffix == ".tsv" else _sniff_separator(path, encoding)
    try:
        return pd.read_csv(path, encoding=encoding, sep=separator, low_memory=False)
    except (UnicodeDecodeError, pd.errors.ParserError, ValueError) as exc:
        raise ReadError(f"Could not parse CSV {path}: {exc}") from exc


def _read_excel(path: Path) -> pd.DataFrame:
    """Read the first sheet of an Excel workbook."""
    try:
        return pd.read_excel(path, sheet_name=0)
    except (ValueError, OSError) as exc:
        raise ReadError(f"Could not read Excel {path}: {exc}") from exc


def _detect_encoding(path: Path) -> str:
    """Return 'utf-8-sig' if a BOM is present, else a UTF-16 guess or utf-8."""
    with path.open("rb") as handle:
        head = handle.read(4)
    if head.startswith(b"\xef\xbb\xbf"):
        return "utf-8-sig"
    if head.startswith((b"\xff\xfe", b"\xfe\xff")):
        return "utf-16"
    return "utf-8"


def _sniff_separator(path: Path, encoding: str) -> str:
    """Best-effort dialect detection for the CSV separator."""
    try:
        with path.open(encoding=encoding, errors="replace", newline="") as handle:
            sample = handle.read(4096)
        dialect = csv.Sniffer().sniff(sample, delimiters=",;\t|")
        return dialect.delimiter
    except csv.Error:
        return ","


def _map_columns(frame: pd.DataFrame, column_map: dict[str, str] | None) -> tuple[pd.DataFrame, tuple[str, ...]]:
    """Map source columns to canonical names.

    Args:
        column_map: Explicit ``{canonical: source_column}`` mapping.

    Returns:
        A tuple of (mapped frame, dropped source columns). A source
        column is dropped only if it maps to no canonical name.
    """
    mapping: dict[str, str] = {}
    if column_map:
        # Invert the documented {canonical: source} form to {source: canonical}.
        for canon, src in column_map.items():
            if src in frame.columns:
                mapping[src] = canon
    else:
        norm = {_norm(c): c for c in frame.columns}
        for canonical, synonyms in _ALIASES.items():
            for syn in synonyms:
                key = _norm(syn)
                if key in norm:
                    mapping[norm[key]] = canonical
                    break

    renamed = {src: canon for src, canon in mapping.items() if src in frame.columns}
    mapped = frame.rename(columns=renamed)
    canonical_names = set(_ALIASES.keys())
    dropped = tuple(
        c for c in frame.columns
        if c not in renamed and _norm(c) not in canonical_names
    )
    return mapped, dropped


def _norm(value) -> str:
    """Normalize a column name for alias lookups."""
    return str(value).strip().lower().replace("_", " ").replace("-", " ")
