"""Merge multiple normalized frames into one unified dataset.

Frames from :mod:`io_reader` already share canonical column names, but
each source may expose a *subset* of the canonical schema (vendors often
send differing columns). Concatenation aligns to the union of all
canonical columns, filling absent columns with NaN so no data is
silently dropped.
"""

from __future__ import annotations

import pandas as pd

from io_reader import Frame


def merge_frames(frames: list[Frame]) -> pd.DataFrame:
    """Row-bind normalized frames into a single frame.

    Args:
        frames: Ordered normalized frames to merge.

    Returns:
        A frame whose columns are the union of all input columns, rows
        concatenated in input order. Missing columns are filled with
        ``NaN``.
    """
    if not frames:
        return pd.DataFrame()

    # Use outer join on columns so a schema union is formed; rows are
    # stacked vertically. Ignore index collisions.
    return pd.concat([f.data for f in frames], ignore_index=True, sort=False)
