# Social Media Scheduler + Analytics

Project 2.5 — schedule social posts ahead of time, publish due posts
through a pluggable publisher, and compute engagement analytics over the
results.

## What it does

1. Queues posts (platform, text, ISO publish time, optional media) in an
   atomic JSON store, validated against a per-platform character limit.
2. Publishes due posts through a `Publisher` abstraction:
   - `mock` — offline; logs each published post to an outbox JSON file for
     analytics (no network needed).
   - `http` — wrapper around a real social API via an injected callable,
     guarded by an env token; fails fast without credentials.
3. Computes analytics (impressions, likes, shares, comments, clicks,
   engagement rate, CTR) per post and per platform, as text, JSON, or CSV.

## Install

```bash
python -m pip install -r requirements.txt
# (core has no third-party requirement; pandas is optional for CSV analysis)
```

Each project runs as a path-runnable script (folder carries the spec
number):

```bash
cd 2.5_Social_Media_Scheduler_And_Analytics
python __main__.py --help
```

## Usage

```bash
# Queue posts (due time is ISO 8601 UTC)
python __main__.py add --queue db.json --id P1 --platform x \
    --text "Launch day!" --due 2026-09-05T10:00:00Z
python __main__.py add --queue db.json --id P2 --platform linkedin \
    --text "How we cut build times by 40%" --due 2026-09-06T08:00:00Z

# List the queue
python __main__.py queue --queue db.json

# Preview what is due without publishing
python __main__.py publish --queue db.json --dry-run

# Publish due posts via the offline mock publisher (logs to outbox.json)
python __main__.py publish --queue db.json --publisher mock --outbox outbox.json

# Analyze engagement (reads a JSON list of engagement records)
python __main__.py analyze --engagements engagement.json
python __main__.py analyze --engagements engagement.json --csv stats.csv
python __main__.py analyze --engagements engagement.json --json
```

## Design

- `content.py` — `Post` model + validation; allowlisted platform slugs and
  per-platform `CHAR_LIMITS`; ISO time parsing.
- `scheduler.py` — `PostQueue`: atomic JSON persistence, due detection,
  `publish_due` (dry-run aware, marks posts published only after success).
- `publishers.py` — `Publisher` ABC; `MockPublisher` (outbox log),
  `HttpPublisher` (token-guarded API seam), `build_publisher` factory.
- `analytics.py` — engagement metrics using `Decimal` (no float drift),
  per-platform aggregation, text/JSON/CSV reports.
- `__main__.py` — argparse CLI (`add`, `queue`, `publish`, `analyze`)
  with `--json`.

## Security

See [`SECURITY.md`](SECURITY.md). Keywords: platform allowlist (no dynamic
API/path targets), single-line text normalization (no payload injection),
atomic store writes, Decimal analytics, env-only API tokens with fast-fail.

## Integration note

The `http` publisher is a decoupled seam: pass a `publish(token, post)`
callable that wraps the SDK of your chosen platform (e.g. X, LinkedIn,
Meta). The tool never hard-codes a vendor URL or builds an endpoint from
untrusted input, and it refuses to run without an explicit
`SOCIAL_API_TOKEN`.
