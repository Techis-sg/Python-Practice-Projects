"""Scheduling for the meeting bot via APScheduler.

Handles the two "automation" pieces:

* One-shot: run a matching/search job at a chosen time.
* Recurring: run on a cron-like schedule (e.g. every morning ready to
  confirm the day's best slot).

The scheduled callable simply ticks a provided :class:`Job` so the CLI
can ask it to find slots and optionally send an invite.
"""

from __future__ import annotations

from typing import Callable

from apscheduler.schedulers.blocking import BlockingScheduler


class Job:
    """A small unit of work the scheduler can tick.

    Args:
        func: Zero-argument callable to run on each trigger.
    """

    def __init__(self, func: Callable[[], None]) -> None:
        self._func = func

    def run(self) -> None:
        self._func()


def run_once(job: Job, when: str, timezone: str = "UTC") -> None:
    """Run ``job`` once at the given ISO/UTC time and exit."""
    scheduler = BlockingScheduler(timezone=timezone)
    scheduler.add_job(job.run, "date", run_date=when)
    scheduler.start()


def run_cron(job: Job, cron: str, timezone: str = "UTC") -> None:
    """Run ``job`` on a cron expression (``minute hour dom mon dow``)."""
    scheduler = BlockingScheduler(timezone=timezone)
    scheduler.add_job(job.run, "cron", **cron_fields(cron))
    scheduler.start()


def cron_fields(expr: str) -> dict:
    """Parse a 5-field cron expression into APScheduler kwargs."""
    parts = expr.split()
    if len(parts) != 5:
        raise ValueError(
            "cron expression must have 5 fields: minute hour day-of-month month day-of-week"
        )
    minute, hour, day, month, dow = parts
    return {
        "minute": minute,
        "hour": hour,
        "day": day,
        "month": month,
        "day_of_week": dow,
    }
