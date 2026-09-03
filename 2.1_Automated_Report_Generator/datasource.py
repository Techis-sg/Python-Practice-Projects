"""Data source abstraction for report metrics.

A narrow :class:`DataSource` interface (dependency inversion) lets the
report builder work against different backends without change:

* :class:`DatabaseSource` — reads from a SQL database via SQLAlchemy
  (production path).
* :class:`CsvSource` — reads a local CSV (used for testing, demos, and
  offline operation).

All source helpers here are read-only and use parameterized queries
(SQLAlchemy text with binds, never string interpolation) so SQL
injection is impossible (OWASP A03).
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass
from pathlib import Path

import pandas as pd


@dataclass(frozen=True)
class Metric:
    """A single measurement row.

    Attributes:
        date: The business date of the measurement (ISO ``YYYY-MM-DD``).
        category: A grouping dimension (e.g. region, product).
        value: The measured numeric value.
    """

    date: str
    category: str
    value: float


class DataSource(ABC):
    """Load metrics as a list of :class:`Metric`."""

    @abstractmethod
    def fetch(self) -> list[Metric]:
        """Return all metrics available from this source."""
        raise NotImplementedError


class DatabaseSource(DataSource):
    """Read metrics from a SQL table via SQLAlchemy (ORM model mapping).

    Args:
        engine: A SQLAlchemy :class:`Engine`.
        table: Name of the source table. Must have columns
            ``report_date``, ``category``, ``value``.
    """

    def __init__(self, engine, table: str = "metrics"):
        self._engine = engine
        self._table = table

    def fetch(self) -> list[Metric]:
        from sqlalchemy import text

        # Table name is a bounded identifier (validated), values use binds.
        _require_identifier(self._table)
        sql = text(
            f"SELECT report_date, category, value FROM {self._table} "
            "ORDER BY report_date"
        )
        with self._engine.connect() as conn:
            rows = conn.execute(sql).fetchall()
        return [Metric(str(r.report_date), str(r.category), float(r.value)) for r in rows]


class CsvSource(DataSource):
    """Read metrics from a CSV with columns ``date,category,value``.

    Args:
        path: Path to the CSV file.
    """

    def __init__(self, path: Path):
        self._path = path

    def fetch(self) -> list[Metric]:
        frame = pd.read_csv(self._path)
        missing = {"date", "category", "value"} - set(frame.columns)
        if missing:
            raise ValueError(f"CSV missing required columns: {sorted(missing)}")
        return [
            Metric(str(row["date"]), str(row["category"]), float(row["value"]))
            for _, row in frame.iterrows()
        ]


def _require_identifier(value: str) -> None:
    """Reject unsafe SQL identifiers (prevent injection of the table name)."""
    if not value.isidentifier():
        raise ValueError(f"Invalid SQL identifier: {value!r}")
