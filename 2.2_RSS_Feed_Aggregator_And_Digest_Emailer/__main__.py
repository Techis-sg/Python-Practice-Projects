"""Command-line interface for the RSS Feed Aggregator & Digest Emailer.

Pulls articles from multiple RSS/Atom feeds, deduplicates, categorizes by
topic, and emails a daily/weekly digest.

Usage:
    python __main__.py digest --feeds-file feeds.txt --out-dir out
    python __main__.py send --feeds http://ex.com/rss https://ex.com/atom \\
        --to me@example.com --dry-run
    python __main__.py schedule --feeds-file feeds.txt --cron "0 8 * * *"

Security notes (OWASP):
- All feed content is escape-safe in the HTML digest (A03 XSS).
- Feed ``href`` links are emitted as data only; nothing is fetched/evaled.
- ``--send`` is dry-runnable; real SMTP needs explicit env creds (A02/A07).
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

__version__ = "0.1.0"
from categorize import categorize
from dedupe import SeenStore, _identity_key, dedupe
from digest import build_digest
from fetch import FetchError, FeedItem, fetch_feeds
from mailer import MailConfig, MailerError, build_digest_message, send
from scheduler import ScheduleError, register_cron

try:
    from rich.console import Console
    from rich.text import Text
    _console = Console(highlight=False, soft_wrap=True, markup=False)
    _HAS_RICH = True
except ImportError:
    _console = None
    _HAS_RICH = False


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="2.2_RSS_Feed_Aggregator_And_Digest_Emailer",
        description="Aggregate RSS/Atom feeds, categorize, and email a digest.",
    )
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")

    sub = parser.add_subparsers(dest="command", required=True)

    for name in ("digest", "send", "schedule"):
        sp = sub.add_parser(name, help=f"{name} a feed digest")
        _add_feed_args(sp)
        sp.add_argument("--state", type=Path, default=Path("seen.json"),
                        help="Seen-item state file (dedup across runs).")
        if name in ("digest", "send"):
            sp.add_argument("--out-dir", type=Path, default=Path("digest_out"))
            sp.add_argument("--title", default="Your Daily Digest")
        if name == "digest":
            sp.add_argument("--json", action="store_true")
        if name == "send":
            sp.add_argument("--to", required=True, help="Comma-separated recipients.")
            sp.add_argument("--subject", default="Daily Feed Digest")
            sp.add_argument("--dry-run", action="store_true")
        if name == "schedule":
            sp.add_argument("--cron", default="0 8 * * *", help="Cron expression.")
            sp.add_argument("--to", required=True)
            sp.add_argument("--subject", default="Daily Feed Digest")
    return parser


def _add_feed_args(p) -> None:
    src = p.add_mutually_exclusive_group(required=True)
    src.add_argument("--feeds", nargs="+", help="Feed URLs or local files.")
    src.add_argument("--feeds-file", type=Path, help="File with one feed URL/path per line.")


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        if args.command == "digest":
            return _run_digest(args, email=False)
        if args.command == "send":
            return _run_digest(args, email=True)
        if args.command == "schedule":
            return _run_schedule(args)
        return 2
    except (FetchError, MailerError, ScheduleError, ValueError, OSError) as exc:
        _abort(str(exc))
        return 2


def _resolve_feeds(args) -> list[str]:
    if args.feeds_file:
        lines = args.feeds_file.read_text(encoding="utf-8").splitlines()
        return [ln.strip() for ln in lines if ln.strip() and not ln.lstrip().startswith("#")]
    return list(args.feeds)


def _prepare_items(args) -> list[FeedItem]:
    feeds = _resolve_feeds(args)
    store = SeenStore(args.state)
    fetched = fetch_feeds(feeds)
    batch = dedupe(fetched)
    prior = store.load()
    fresh = [it for it in batch if _key(it) not in prior]
    store.mark_seen(fresh)
    return categorize(fresh)


def _key(item: FeedItem) -> str:
    return _identity_key(item)


def _run_digest(args, email: bool) -> int:
    items = _prepare_items(args)
    plain, html = build_digest(items, title=args.title)

    if email:
        message = build_digest_message(
            args.subject,
            [t.strip() for t in args.to.split(",") if t.strip()],
            plain, html,
        )
        result = send(MailConfig.from_env(), message, dry_run=args.dry_run)
        _panel(f"Digest emailed: {result if args.dry_run else args.to} ({len(items)} new items)")
        return 0

    args.out_dir.mkdir(parents=True, exist_ok=True)
    plain_path = args.out_dir / "digest.txt"
    html_path = args.out_dir / "digest.html"
    plain_path.write_text(plain, encoding="utf-8")
    html_path.write_text(html, encoding="utf-8")
    _panel(f"Digest built: {len(items)} new items")
    _line("plain", "green", str(plain_path))
    _line("html", "green", str(html_path))
    if args.json:
        print(json.dumps({
            "new_items": len(items),
            "topics": sorted({t for it in items for t in it.topics} or ["Other"]),
            "plain": str(plain_path),
            "html": str(html_path),
        }, indent=2))
    return 0


def _run_schedule(args) -> int:
    def job() -> list:
        items = _prepare_items(args)
        plain, html = build_digest(items, title=args.title)
        message = build_digest_message(
            args.subject, [t.strip() for t in args.to.split(",") if t.strip()], plain, html,
        )
        send(MailConfig.from_env(), message)
        return items

    register_cron(job, args.cron, _resolve_feeds(args))
    _panel(f"Scheduled digest job (cron: {args.cron}). Press Ctrl+C to stop.")
    try:
        import time
        while True:
            time.sleep(60)
    except KeyboardInterrupt:
        return 0


def _panel(message: str) -> None:
    if _HAS_RICH:
        _console.print(Text(message, style="bold cyan"))
    else:
        print(message)


def _line(label: str, style: str, detail: str) -> None:
    if _HAS_RICH:
        _console.print(Text.assemble(("  ", None), (label, style), (" ", None), detail))
    else:
        print(f"  {label}  {detail}")


def _abort(message: str) -> None:
    print(f"2.2_RSS_Feed_Aggregator_And_Digest_Emailer: error: {message}", file=sys.stderr)


if __name__ == "__main__":
    raise SystemExit(main())
