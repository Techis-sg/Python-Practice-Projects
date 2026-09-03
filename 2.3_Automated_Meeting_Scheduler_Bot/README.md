# Automated Meeting Scheduler Bot

Project 2.3 — given a set of participants' calendar availability, find
the common free slot(s) and auto-send a meeting invitation with the best
option.

## What it does

1. Reads a schedule (participants + their busy windows, plus the search
   window and time zone).
2. Computes timezone-aware **common free slots** across all participants
   (union of busy blocks, then maximal gaps), excluding weekends by
   default, split into the desired meeting length.
3. Picks the best (earliest) slot and builds an RFC 5545 `.ics`
   invitation with the organizer and all attendees.
4. **Emails** the invitation via SMTP (STARTTLS) — dry-runnable — with
   an optional scheduled trigger.

## Install

```bash
python -m pip install -r requirements.txt
# APScheduler for scheduling
# optional: google-api-python-client + google-auth for the Google backend
```

Everything except the Google Calendar live path uses the Python
standard library (`zoneinfo` for time zones, `datetime`, `smtplib`,
`email`). Verified on Python 3.14; compatible with 3.9+.

## Usage

Create a schedule JSON file:

```json
{
  "participants": ["alice@example.com", "bob@example.com", "carol@example.com"],
  "window_start": "2026-09-04T09:00:00",
  "window_end": "2026-09-04T17:00:00",
  "timezone": "America/New_York",
  "busy": {
    "alice@example.com": [["09:00", "11:00"], ["14:00", "15:30"]],
    "bob@example.com": [["10:30", "12:00"]],
    "carol@example.com": [["09:00", "09:30"]]
  }
}
```

Busy windows can be `"HH:MM"` (same day as the window) or full ISO
datetimes. With `--backend google`, `busy` is ignored and busy blocks are
read live from Google Calendar for each participant.

```bash
# Find common free slots (30-minute)
python __main__.py slots --schedule schedule.json --duration 30

# Output as JSON
python __main__.py slots --schedule schedule.json --json

# Build an .ics invitation for the best slot
python __main__.py invite --schedule schedule.json \
    --subject "Sprint Planning" --organizer alice@example.com --out invite.ics

# Email it (dry-run first)
python __main__.py invite --schedule schedule.json \
    --subject "Sprint Planning" --organizer alice@example.com --send --dry-run

# Email for real (set SMTP_USER / SMTP_PASSWORD)
python __main__.py invite --schedule schedule.json \
    --subject "Sprint Planning" --organizer alice@example.com --send
```

`slots` supports `--duration MIN` and `--include-weekend`.
`invite` supports `--description`, `--location`, `--out FILE`,
`--send`, `--dry-run`, `--smtp-host`, `--smtp-port`, `--no-tls`.

Scheduling is provided by APScheduler via the `scheduler` module
(`run_once` at an ISO time, or `run_cron` with a 5-field cron
expression).

## Design

- `calendar_provider.py` — `CalendarProvider` abstraction (dependency
  inversion) with a tested in-code `DefaultCalendar` and a lazily
  loaded `GoogleCalendar`; `build_calendar` factory.
- `slots.py` — timezone-aware free-slot finder (union → gaps →
  duration/ weekend filtering).
- `invite.py` — RFC 5545 `.ics` generation (injection-safe) + email build.
- `mailer.py` — smtplib delivery with dry-run.
- `scheduler.py` — APScheduler one-shot and cron triggers.
- `__main__.py` — argparse CLI (`slots`, `invite`) with `--json`.

## Security

See [`SECURITY.md`](SECURITY.md). Verified: ICS injection through a
hostile subject is neutralized (A03), SMTP credentials are env-only and
delivery is dry-runnable (A02/A07), and no input-derived URL is fetched.
