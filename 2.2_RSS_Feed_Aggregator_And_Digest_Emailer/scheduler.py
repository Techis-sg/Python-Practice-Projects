"""Scheduling bridge (APScheduler).

Registers a digest-generation job on an APScheduler cron trigger.
"""

from __future__ import annotations

from typing import Callable


class ScheduleError(Exception):
    """Raised when a schedule expression is invalid or APScheduler is missing."""


def register_cron(job_func: Callable[[], list], cron: str, feeds: list[str]) -> None:
    """Register ``job_func`` to build+send a digest on a cron schedule.

    Args:
        job_func: Zero-arg callable that returns a summary (or raises).
        cron: Five-field cron string, e.g. ``"0 8 * * *"``.
        feeds: Feed sources (for the printed schedule summary).

    Raises:
        ScheduleError: If the cron expression is invalid.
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
