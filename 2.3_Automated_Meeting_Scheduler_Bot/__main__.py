"""Command-line interface for the meeting scheduler bot.

Commands:

* ``slots``  — find common free slots for a set of participants in a window.
* ``invite`` — pick a slot, build an ``.ics`` invite, and (optionally) email it.

Participants and their busy windows are supplied either as a schedule
JSON file (offline ``default`` backend) or via the ``google`` backend
(service-account credentials / ``--service-account``).

Example schedule JSON::

    {
      "participants": ["alice@example.com", "bob@example.com"],
      "window_start": "2026-09-04T09:00:00",
      "window_end": "2026-09-04T17:00:00",
      "timezone": "America/New_York",
      "busy": {
        "alice@example.com": [["09:30", "12:00"]],
        "bob@example.com": [["13:00", "15:00"]]
      }
    }
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime
from zoneinfo import ZoneInfo

__version__ = "0.1.0"
from calendar_provider import DefaultCalendar, build_calendar
from invite import Invite, build_ics, build_mail
from mailer import Mailer
from slots import find_free_slots, slots_of_duration


def _load_schedule(path: str) -> dict:
    with open(path, "r", encoding="utf-8") as fh:
        return json.load(fh)


def _default_calendar(schedule: dict, tzinfo: ZoneInfo) -> DefaultCalendar:
    calendar = DefaultCalendar()
    start, end = _window(schedule, tzinfo)
    anchor = start.date()
    for participant, windows in schedule.get("busy", {}).items():
        for (token_start, token_end) in windows:
            start_dt = _parse_local(token_start, tzinfo, anchor)
            end_dt = _parse_local(token_end, tzinfo, anchor)
            calendar.add_busy(participant, start_dt, end_dt)
    return calendar


def _window(schedule: dict, tzinfo: ZoneInfo) -> tuple[datetime, datetime]:
    start = _parse_local(schedule["window_start"], tzinfo)
    end = _parse_local(schedule["window_end"], tzinfo)
    return start, end


def _parse_local(value: str, tzinfo: ZoneInfo, anchor=None) -> datetime:
    """Parse a busy token: 'HH:MM' (resolved against ``anchor``) or ISO datetime."""
    text = value.strip()
    if len(text.split(":")) == 2:
        if anchor is None:
            raise ValueError(f"time-only busy token {text!r} needs a window date")
        hour, minute = (int(part) for part in text.split(":"))
        return datetime(anchor.year, anchor.month, anchor.day, hour, minute, tzinfo=tzinfo)
    dt = datetime.fromisoformat(text)
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=tzinfo)
    return dt


def _make_calendar(schedule: dict, args) -> DefaultCalendar:
    tz = ZoneInfo(schedule.get("timezone", "UTC"))
    if args.backend == "google":
        # Production path — requires google-api-python-client + creds.
        from calendar_provider import GoogleCalendar
        try:
            from google.oauth2 import service_account
            from googleapiclient.discovery import build
        except ImportError as exc:  # pragma: no cover
            raise SystemExit(
                "google backend requires: pip install google-api-python-client "
                "google-auth; or use --backend default"
            ) from exc
        if not args.service_account:
            raise SystemExit("--service-account FILE is required with the google backend")
        creds = service_account.Credentials.from_service_account_file(
            args.service_account,
            scopes=["https://www.googleapis.com/auth/calendar.readonly"],
        )
        service = build("calendar", "v3", credentials=creds)
        return GoogleCalendar(service, schedule.get("calendar_id", "primary"))
    return _default_calendar(schedule, tz)


def cmd_slots(schedule: dict, args) -> int:
    tz = ZoneInfo(schedule.get("timezone", "UTC"))
    start, end = _window(schedule, tz)
    calendar = _make_calendar(schedule, args)
    participants = schedule["participants"]
    free = find_free_slots(calendar, participants, start, end)
    free = slots_of_duration(free, args.duration, skip_weekends=not args.include_weekend)
    free.sort(key=lambda s: s.start)
    if args.json:
        print(json.dumps({
            "slots": [
                {"start": s.start.isoformat(), "end": s.end.isoformat()}
                for s in free
            ]
        }, indent=2))
        return 0
    if not free:
        print("No common free slots found.")
        return 1
    for i, s in enumerate(free, 1):
        print(f"{i}. {s.start:%Y-%m-%d %H:%M} -> {s.end:%H:%M}  ({s.end - s.start})")
    return 0


def cmd_invite(schedule: dict, args) -> int:
    tz = ZoneInfo(schedule.get("timezone", "UTC"))
    start, end = _window(schedule, tz)
    calendar = _make_calendar(schedule, args)
    participants = schedule["participants"]
    free = find_free_slots(calendar, participants, start, end)
    if not free:
        print("No common free slot available; no invite sent.")
        return 1
    chosen = free[0]
    invite = Invite(
        summary=args.subject,
        start=chosen.start,
        end=chosen.end,
        organizer=args.organizer,
        attendees=participants,
        description=args.description,
        location=args.location,
    )
    ics = build_ics(invite)
    if args.out:
        with open(args.out, "w", encoding="utf-8") as fh:
            fh.write(ics)
        print(f"ICS written: {args.out}")
    if args.send:
        msg = build_mail(invite, ics)
        host = args.smtp_host or "localhost"
        Mailer(host, args.smtp_port, use_tls=not args.no_tls).send(msg, args.dry_run)
        print(
            f"Invite for '{args.subject}' "
            f"[{chosen.start:%Y-%m-%d %H:%M} -> {chosen.end:%H:%M}] "
            f"prepared for {', '.join(participants)}"
        )
    else:
        print(
            f"Invite for '{args.subject}' "
            f"[{chosen.start:%Y-%m-%d %H:%M} -> {chosen.end:%H:%M}] built"
        )
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="2.3_Automated_Meeting_Scheduler_Bot", description=__doc__)
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    sub = parser.add_subparsers(dest="command", required=True)

    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--schedule", required=True, help="JSON schedule file (see --help)")
    common.add_argument("--backend", choices=["default", "google"], default="default")
    common.add_argument("--service-account", help="path to Google service-account JSON")

    p = sub.add_parser("slots", parents=[common], help="find common free slots")
    p.add_argument("--duration", type=int, default=30, help="slot length in minutes")
    p.add_argument("--include-weekend", action="store_true", help="allow weekend slots")
    p.add_argument("--json", action="store_true", help="machine-readable output")
    p.set_defaults(func=cmd_slots)

    q = sub.add_parser("invite", parents=[common], help="build/send an invitation")
    q.add_argument("--subject", required=True, help="meeting subject")
    q.add_argument("--organizer", required=True, help="organizer email")
    q.add_argument("--description", default="")
    q.add_argument("--location", default="")
    q.add_argument("--out", help="write .ics to this file")
    q.add_argument("--send", action="store_true", help="email the invitation")
    q.add_argument("--dry-run", action="store_true", help="validate without sending")
    q.add_argument("--smtp-host", default=None)
    q.add_argument("--smtp-port", type=int, default=587)
    q.add_argument("--no-tls", action="store_true")
    q.set_defaults(func=cmd_invite)

    return parser


def main(argv=None) -> int:
    args = build_parser().parse_args(argv)
    try:
        schedule = _load_schedule(args.schedule)
    except Exception as exc:
        print(f"error reading schedule: {exc}", file=sys.stderr)
        return 2
    try:
        return args.func(schedule, args)
    except SystemExit:
        raise
    except Exception as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
