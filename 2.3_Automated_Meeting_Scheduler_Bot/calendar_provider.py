"""Calendar availability providers.

A narrow :class:`CalendarProvider` abstraction (dependency inversion)
lets the slot finder work against different backends:

* :class:`GoogleCalendar` — reads busy blocks from Google Calendar via
  the google-api-python-client (production path, lazily imported so the
  package works without Google dependencies installed).
* :class:`DefaultCalendar` — a plain in-code calendar for tests and
  offline use; participants "sign up" with busy blocks.

Every provider returns absolute, timezone-aware time ranges so the slot
finder never mixes "wall-clock" and absolute times.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass
from datetime import datetime, timezone


@dataclass(frozen=True)
class BusyBlock:
    """An occupied time range.

    Attributes:
        start: Absolute, timezone-aware start time.
        end: Absolute, timezone-aware end time.
    """

    start: datetime
    end: datetime


class CalendarProvider(ABC):
    """Provide a participant's set of busy blocks."""

    @abstractmethod
    def busy_blocks(self, participant: str, window_start: datetime, window_end: datetime) -> list[BusyBlock]:
        """Return busy blocks overlapping ``[window_start, window_end]``."""
        raise NotImplementedError


class DefaultCalendar(CalendarProvider):
    """In-memory calendar used for tests and offline operation.

    Use :meth:`add_busy` to record when a participant is occupied.
    """

    def __init__(self):
        self._blocks: dict[str, list[BusyBlock]] = {}

    def add_busy(self, participant: str, start: datetime, end: datetime) -> None:
        """Mark ``participant`` busy from ``start`` to ``end``."""
        self._blocks.setdefault(participant, []).append(BusyBlock(start, end))

    def busy_blocks(self, participant, window_start, window_end):
        blocks = []
        for b in self._blocks.get(participant, []):
            if _overlaps(b, window_start, window_end):
                blocks.append(_clamp(b, window_start, window_end))
        return blocks


class GoogleCalendar(CalendarProvider):
    """Google Calendar backing provider (google-api-python-client).

    Requires service-account or OAuth credentials. Construction does not
    touch the network; provide a ready Google service object.

    Args:
        service: A Google Calendar v3 service (``build("calendar","v3",...)``).
    """

    def __init__(self, service, calendar_id: str = "primary"):
        self._service = service
        self._calendar_id = calendar_id

    def busy_blocks(self, participant, window_start, window_end):
        request = {
            "timeMin": window_start.isoformat(),
            "timeMax": window_end.isoformat(),
            "items": [{"id": self._calendar_id}],
        }
        body = self._service.freebusy().query(body=request).execute()
        results = []
        for cal in body.get("calendars", {}).values():
            for period in cal.get("busy", []):
                start = _parse_dt(period["start"])
                end = _parse_dt(period["end"])
                if _overlaps(BusyBlock(start, end), window_start, window_end):
                    results.append(_clamp(BusyBlock(start, end), window_start, window_end))
        return results


def build_calendar(backend: str, **kwargs) -> CalendarProvider:
    """Factory: return a provider for ``backend`` in ``{"default", "google"}``.

    Args:
        backend: Provider name.
        **kwargs: Provider constructor arguments.

    Returns:
        A :class:`CalendarProvider`.
    """
    if backend == "default":
        return kwargs.get("calendar") or DefaultCalendar()
    if backend == "google":
        if "service" not in kwargs:
            raise ValueError("A 'service' (Google Calendar v3) is required for the google backend")
        return GoogleCalendar(kwargs["service"], kwargs.get("calendar_id", "primary"))
    raise ValueError(f"Unknown calendar backend: {backend!r}")


def _parse_dt(value: str) -> datetime:
    """Parse an ISO 8601 datetime; naive values are treated as UTC."""
    text = value.strip()
    dt = datetime.fromisoformat(text.replace("Z", "+00:00"))
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt


def _overlaps(block: BusyBlock, start: datetime, end: datetime) -> bool:
    return block.start < end and block.end > start


def _clamp(block: BusyBlock, start: datetime, end: datetime) -> BusyBlock:
    return BusyBlock(
        max(block.start, start),
        min(block.end, end),
    )
