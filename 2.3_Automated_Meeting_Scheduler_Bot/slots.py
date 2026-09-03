"""Free-slot finding across participants.

Finds time ranges in which *all* participants are free within a working
window. The algorithm:

1. Merge every participant's busy blocks into a single "someone is busy"
   set (union), clamped to the window.
2. Walk the window and emit maximal gaps where nobody is busy.
3. Optionally split gaps into contiguous slots of the desired duration
   and skip weekends.

All datetimes are timezone-aware; the window is defined in a fixed time
zone, so DST is handled by ``zoneinfo`` automatically.
"""

from __future__ import annotations

import bisect
from dataclasses import dataclass
from datetime import datetime, timedelta

from calendar_provider import BusyBlock, CalendarProvider


@dataclass(frozen=True)
class FreeSlot:
    """A span where all participants are free.

    Attributes:
        start: Timezone-aware start.
        end: Timezone-aware end.
    """

    start: datetime
    end: datetime


def find_free_slots(
    calendar: CalendarProvider,
    participants: list[str],
    window_start: datetime,
    window_end: datetime,
) -> list[FreeSlot]:
    """Return maximal free gaps common to all ``participants``.

    Args:
        calendar: Provider of each participant's busy blocks.
        participants: Emails/IDs of the attendees.
        window_start: Start of the search window (aware).
        window_end: End of the search window (aware).

    Returns:
        Maximal free-smart ranges, sorted ascending.
    """
    if window_start >= window_end:
        return []

    # Union of all busy blocks, clamped to window.
    union: list[BusyBlock] = []
    for person in participants:
        for b in calendar.busy_blocks(person, window_start, window_end):
            union.append(b)
    merged = _merge(union)

    # Emit gaps between busy blocks and the window edges.
    slots: list[FreeSlot] = []
    cursor = window_start
    for block in sorted(merged, key=lambda b: b.start):
        if block.start > cursor:
            slots.append(FreeSlot(cursor, block.start))
        cursor = max(cursor, block.end)
    if cursor < window_end:
        slots.append(FreeSlot(cursor, window_end))
    return slots


def slots_of_duration(slots: list[FreeSlot], duration_minutes: int, skip_weekends: bool = True) -> list[FreeSlot]:
    """Split maximal free gaps into contiguous slots of ``duration_minutes``.

    Args:
        slots: Free gaps from :func:`find_free_slots`.
        duration_minutes: Desired meeting length.
        skip_weekends: If True, do not produce slots spanning weekends.

    Returns:
        Contiguous slots, each ``duration_minutes`` long.
    """
    if duration_minutes <= 0:
        raise ValueError("duration_minutes must be positive")
    step = timedelta(minutes=duration_minutes)
    result: list[FreeSlot] = []
    for gap in slots:
        t = gap.start
        while t + step <= gap.end + timedelta(seconds=1):
            end = t + step
            if not skip_weekends or _no_weekend(t, end):
                result.append(FreeSlot(t, end))
            t += step
    return result


def _no_weekend(start: datetime, end: datetime) -> bool:
    """True if both moments fall on the same week (no weekend crossed)."""
    d = start.date()
    while d < end.date():
        if d.weekday() >= 5:  # Sat/Sun
            return False
        d += timedelta(days=1)
    return end.weekday() < 5


def _merge(blocks: list[BusyBlock]) -> list[BusyBlock]:
    """Merge overlapping/adjacent busy blocks into a minimal disjoint set."""
    if not blocks:
        return []
    ordered = sorted(blocks, key=lambda b: (b.start, b.end))
    merged: list[BusyBlock] = [ordered[0]]
    for b in ordered[1:]:
        last = merged[-1]
        if b.start <= last.end:
            merged[-1] = BusyBlock(last.start, max(last.end, b.end))
        else:
            merged.append(b)
    return merged
