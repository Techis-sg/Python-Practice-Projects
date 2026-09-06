"""Attendance logging: deduplicated CSV writes of name/date/time entries.

The CSV is append-only. Each person is logged at most once per day. Unknown
faces are never written by this module — it is only called with a known name.
The storage format is deliberately simple so it can be swapped for SQLite
later without changing callers (log_attendance / read_attendance are the only
entry points).
"""

import csv
import logging
import os
from datetime import date, datetime
from pathlib import Path

import config

logger = logging.getLogger(__name__)

HEADER = ["name", "date", "time"]


def _ensure_header(path: Path) -> None:
    """Create attendance.csv with a header row if it does not exist.

    Args:
        path: Path to the attendance CSV file.
    """
    if path.suffix.lower() != ".csv":
        raise ValueError(f"Expected a .csv path, got {path}")
    if path.exists():
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as fh:
        csv.writer(fh).writerow(HEADER)
    logger.info("Created attendance file at %s", path)


def _read_rows(path: Path) -> list[dict[str, str]]:
    """Read all attendance rows as list of dicts keyed by header.

    Args:
        path: Path to the attendance CSV file.

    Returns:
        List of row dicts (empty if file missing/empty).
    """
    if not path.exists():
        return []
    try:
        with path.open("r", newline="", encoding="utf-8") as fh:
            reader = csv.DictReader(fh)
            return list(reader)
    except Exception as exc:
        logger.warning("Failed to read attendance file: %s", exc)
        return []


def has_logged_today(name: str, date_str: str | None = None) -> bool:
    """Return True if `name` already has an attendance row for the given date.

    Args:
        name: Person's name to check.
        date_str: ISO date (YYYY-MM-DD). Defaults to today.

    Returns:
        True if an entry exists for that person on that date.
    """
    date_str = date_str or date.today().isoformat()
    for row in _read_rows(config.ATTENDANCE_FILE):
        if row.get("name") == name and row.get("date") == date_str:
            return True
    return False


def log_attendance(name: str) -> bool:
    """Log an attendance entry for `name`, deduplicating per day.

    Appends (name, date, time) only if that person has not already been logged
    for today. Creates the CSV with a header if it does not exist.

    Args:
        name: The recognized person's name.

    Returns:
        True if a new row was written, False if already logged today.
    """
    path = config.ATTENDANCE_FILE
    today = date.today().isoformat()
    now = datetime.now().strftime("%H:%M:%S")

    if has_logged_today(name, today):
        logger.info("%s already logged today; skipping", name)
        return False

    _ensure_header(path)
    with path.open("a", newline="", encoding="utf-8") as fh:
        csv.writer(fh).writerow([name, today, now])
    logger.info("Logged attendance: %s at %s on %s", name, now, today)
    return True


def read_attendance(date_str: str | None = None) -> list[dict[str, str]]:
    """Return attendance rows, optionally filtered to a single date.

    Args:
        date_str: ISO date (YYYY-MM-DD) to filter by, or None for all rows.

    Returns:
        List of {name, date, time} dicts matching the filter.
    """
    rows = _read_rows(config.ATTENDANCE_FILE)
    if date_str:
        rows = [r for r in rows if r.get("date") == date_str]
    return rows


def report_attendance(date_str: str | None = None) -> str:
    """Format attendance rows as a human-readable block for CLI display.

    Args:
        date_str: Optional ISO date to filter by.

    Returns:
        Multi-line string describing the attendance report.
    """
    rows = read_attendance(date_str)
    if not rows:
        label = date_str or "all dates"
        return f"No attendance records found for {label}."

    lines = [f"Attendance report: {date_str or 'all dates'}", "-" * 40]
    for row in rows:
        lines.append(f"{row['name']:<20} {row['date']}  {row['time']}")
    return os.linesep.join(lines)
