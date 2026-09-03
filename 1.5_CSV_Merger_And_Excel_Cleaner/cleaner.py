"""Data cleaning: normalize types, handle missing values, drop duplicates.

Cleaning is applied column-specifically so it is safe to target the same
canonical column across files that may hold them with different dtypes
(CSV reads everything as strings; Excel may read numerics natively).

Type coercion never mutates the caller's frame in place; a new frame is
returned so a failed clean cannot corrupt an in-memory dataset mid-pipe.
"""

from __future__ import annotations

from dataclasses import dataclass

import pandas as pd

_NUMERIC_COLUMNS = {"amount", "customer_id", "qty", "quantity", "unit", "units"}
_DATE_COLUMNS = {"date", "order_date", "invoice_date", "created"}


@dataclass(frozen=True)
class CleanStats:
    """Counts produced by a cleaning pass.

    Attributes:
        filled: Number of missing cells that were filled.
        deduped: Number of duplicate rows removed.
        coerced: Number of cells whose type was normalized.
    """

    filled: int
    deduped: int
    coerced: int


def clean(
    frame: pd.DataFrame,
    fill_value: str = "",
    drop_duplicates: bool = True,
    strict_numeric: bool = False,
) -> tuple[pd.DataFrame, CleanStats]:
    """Return a cleaned copy of ``frame``.

    Args:
        frame: The frame to clean (not modified).
        fill_value: Value to substitute for missing cells.
        drop_duplicates: If True, remove fully-identical rows.
        strict_numeric: If True, non-convertible values become NaN
            instead of being left as strings.

    Returns:
        A (cleaned frame, stats) tuple.
    """
    from copy import deepcopy

    work = deepcopy(frame)
    filled, coerced = _coerce_types(work, strict_numeric, fill_value)

    deduped = 0
    if drop_duplicates:
        before = len(work)
        work = work.drop_duplicates()
        deduped = before - len(work)

    return work, CleanStats(filled=filled, deduped=deduped, coerced=coerced)


def _coerce_types(frame: pd.DataFrame, strict: bool, fill_value: str) -> tuple[int, int]:
    """Coerce numeric/date columns and fill missing values.

    Returns:
        (filled_count, coerced_count).
    """
    filled = 0
    coerced = 0

    for col in frame.columns:
        name = str(col).strip().lower().replace("_", " ")
        series = frame[col]

        if name in _NUMERIC_COLUMNS:
            normalized = _parse_numeric(series, strict)
            coerced += int(_count_changed(series, normalized))
            frame[col] = normalized
        elif name in _DATE_COLUMNS:
            normalized = pd.to_datetime(series, errors="coerce")
            coerced += int(_count_changed(series, normalized))
            frame[col] = normalized
        else:
            # Non-target columns: drop common empty sentinels to real NA.
            frame[col] = series.replace({"": None, "NA": None, "N/A": None, "null": None})

        filled += _fill_missing(frame, col, fill_value)

    return filled, coerced


def _count_changed(before: pd.Series, after: pd.Series) -> int:
    """Count cells whose value changed during coercion."""
    before_s = before.astype(str)
    after_s = after.astype(str)
    return int((before_s != after_s).sum())


def _parse_numeric(series: pd.Series, strict: bool) -> pd.Series:
    """Attempt numeric conversion of a string series.

    Empty strings and common non-numeric placeholders become NaN. Unless
    ``strict``, values that still can't convert are preserved as original
    strings (retaining data) and simply marked not-coerced.
    """
    cleaned = series.replace({"": None, "$": "", ",": "", "-": None, "N/A": None, "NA": None})
    numeric = pd.to_numeric(cleaned, errors="coerce")
    if strict:
        return numeric
    # Keep original text where numeric conversion produced NaN.
    still_nan = numeric.isna() & cleaned.notna()
    result = numeric.astype("object").copy()
    result[still_nan] = cleaned[still_nan]
    return result


def _fill_missing(frame: pd.DataFrame, col: str, fill_value: str) -> int:
    """Fill NA cells in ``col`` with ``fill_value``; return count filled."""
    missing = frame[col].isna().sum()
    if missing and fill_value:
        frame[col] = frame[col].fillna(fill_value)
    return int(missing)
