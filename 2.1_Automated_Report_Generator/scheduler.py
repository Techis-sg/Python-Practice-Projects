"""Scheduling bridge (APScheduler).

Wraps APScheduler's background job scheduling behind a thin function so
the CLI can register a cron job that runs the report pipeline on a
schedule, e.g. ``0 9 * * mon-fri``.
"""

from __future__ import annotations

from typing import Callable


class ScheduleError(Exception):
    """Raised when a schedule expression is invalid."""


def register_cron(job_func: Callable[[], None], cron: str) -> None:
    """Register ``job_func`` to run on an APScheduler cron expression.

    Args:
        job_func: Zero-arg callable to run.
        cron: Five/six-field cron string, e.g. ``"0 9 * * mon-fri"``.

    Raises:
        ScheduleError: If the cron expression is invalid or APScheduler
            is unavailable.
    """
    try:
        from apscheduler.schedulers.background import BackgroundScheduler
        from apscheduler.triggers.cron import CronTrigger
    except ImportError as exc:
        raise ScheduleError("APScheduler is not installed (pip install APScheduler)") from exc

    try:
        trigger = CronTrigger.from_crontab(cron)
    except ValueError as exc:
        raise ScheduleError(f"Invalid cron expression {cron!r}: {exc}") from exc

    scheduler = BackgroundScheduler()
    scheduler.add_job(job_func, trigger=trigger)
    scheduler.start()
