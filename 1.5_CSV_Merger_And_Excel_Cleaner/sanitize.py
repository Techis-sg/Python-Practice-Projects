"""Neutralize spreadsheet formula injection in export data.

When a merged dataset is written to CSV/XLSX, a cell whose string value
begins with a spreadsheet formula trigger character (``=``, ``+``, ``-``,
``@``) will be reinterpreted as a formula or auto-converted by Excel when
a user opens the file. A malicious source file can smuggle
``=HYPERLINK(...)``, ``=cmd|...``, ``@SUM`` etc. that would then execute
in the viewer. This is a form of OWASP A03 (injection) / A08 (data
integrity).

We neutralize such cells by prefixing a single quote ``'`` (the standard
Excel escaping that forces text), preserving the original value as
visible text, and report how many cells were neutralized so the pipeline
remains transparent and non-destructive to legitimate data.
"""

from __future__ import annotations

import pandas as pd

# Characters Excel/Sheets interpret as formula or command starts.
_TRIGGER_CHARS: tuple[str, ...] = ("=", "+", "-", "@")
_ESCAPE_PREFIX = "'"


def neutralize_formulas(frame: pd.DataFrame) -> tuple[pd.DataFrame, int]:
    """Return a copy of ``frame`` with formula-trigger cells escaped.

    Only string cells in object/string columns are considered. Numeric
    cells are never touched (a leading ``-`` is a valid number).

    Returns:
        A (sanitized frame, neutralized_count) tuple. The input is not
        modified.
    """
    from copy import deepcopy

    work = deepcopy(frame)
    neutralized = 0

    for col in work.columns:
        series = work[col]
        if not _is_text_column(series):
            continue

        def _escape(value):
            return _escape_cell(value)

        mask = series.map(_is_triggering_string)
        neutralized += int(mask.sum())
        if mask.any():
            work[col] = series.mask(mask, series[mask].map(_escape))

    return work, neutralized


def _is_text_column(series: pd.Series) -> bool:
    """True if the column holds string/object data (not purely numeric)."""
    return series.dtype.kind in {"O", "U", "S"} or not pd.api.types.is_numeric_dtype(series)


def _is_triggering_string(value) -> bool:
    """True if ``value`` is a non-empty string starting with a trigger char."""
    if not isinstance(value, str) or not value:
        return False
    return value[0] in _TRIGGER_CHARS


def _escape_cell(value):
    """Return ``value`` with a text-forcing prefix to disarm formula use."""
    if not isinstance(value, str):
        return value
    return _ESCAPE_PREFIX + value
