# RSS Feed Aggregator & Digest Emailer

Project 2.2 — pull articles from multiple RSS/Atom feeds, deduplicate,
categorize by keyword/topic, and email a daily/weekly digest.

## What it does

1. Fetches RSS 2.0 and Atom feeds (URLs or local files) via `feedparser`.
2. Flattens entries into a plain-text model (`title`, `link`, `summary`,
   `published`, `source`), stripping HTML tags/entities from untrusted
   content.
3. Deduplicates **within a run** (cross-feed) by normalized link/title,
   and **across runs** via a persisted JSON "seen" store so scheduled
   digests only report new items.
4. Categorizes each item by topic using whole-word keyword rules.
5. Renders a grouped **plain-text + HTML** digest (XSS-safe).
6. Emails it with **smtplib** (STARTTLS), dry-runnable, on an
   **APScheduler** cron.

## Install

```bash
python -m pip install -r requirements.txt
# feedparser, APScheduler, rich(optional)
```

Python 3.9+ compatible; verified on 3.14.

## Usage

Feeds can be given directly or via a file (one per line, `#` comments):

```bash
# Build a digest locally (writes digest.txt + digest.html)
python __main__.py digest --feeds http://ex.com/rss https://ex.com/atom \
    --out-dir out --state seen.json

# Or read feeds from a file
python __main__.py digest --feeds-file feeds.txt --out-dir out --state seen.json

# Email the digest (dry-run first!)
python __main__.py send --feeds-file feeds.txt \
    --to me@example.com,team@example.com --state seen.json --dry-run

# Email for real (set SMTP_USER/SMTP_PASSWORD)
python __main__.py send --feeds-file feeds.txt --to me@example.com --state seen.json

# Run on a schedule
python __main__.py schedule --feeds-file feeds.txt --to me@example.com \
    --cron "0 8 * * *" --state seen.json
```

`--feeds` and `--feeds-file` are mutually exclusive. Local file paths are
accepted for offline/air-gapped operation and testing.

### Options

| Flag | Effect |
|------|--------|
| `--state FILE` | Seen-item JSON store for cross-run dedupe (default `seen.json`). |
| `--out-dir DIR` | Where `digest.txt`/`digest.html` are written (`digest`). |
| `--title T` | Digest heading. |
| `--to A,B` | Comma-separated recipients (`send`/`schedule`). |
| `--subject S` | Email subject (`send`/`schedule`). |
| `--dry-run` | Validate + print without sending. |
| `--cron EXP` | APScheduler cron expression (`schedule`). |
| `--json` | Machine-readable summary (`digest`). |

## Design

- `fetch.py` — feed loading + untrusted-content sanitization (`FeedItem`).
- `dedupe.py` — in-batch and persisted (`SeenStore`) deduplication.
- `categorize.py` — keyword/topic classification (data-driven rules).
- `digest.py` — plain-text + XSS-safe HTML digest rendering.
- `mailer.py` — smtplib multipart/alternative delivery (dry-run).
- `scheduler.py` — APScheduler cron registration.
- `__main__.py` — argparse CLI with `--json` output.

All modules are Python 3.9+ compatible and follow SOLID separation.

## Security

See [`SECURITY.md`](SECURITY.md). Highlights: hostile feed HTML is
stripped and HTML-escaped in the email body (A03 XSS, double-layered and
verified); feed content is never executed; the seen-state is written
atomically (A09); SMTP creds are env-only and email is dry-runnable (A02/A07).
