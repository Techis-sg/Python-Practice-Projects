"""Command-line interface for the Social Media Scheduler + Analytics.

Commands:

* ``add``      — add a post to the schedule queue.
* ``queue``    — list queued posts.
* ``publish``  — publish due posts via a publisher (dry-run by default).
* ``analyze``  — compute engagement analytics from an engagement JSON file.

Paths are self-contained package runs (absolute imports), so the tool is
invoked by path, e.g. ``python __main__.py ...`` from the project dir.
"""

from __future__ import annotations

import argparse
import json
import sys

from analytics import aggregate, load_engagement_rows, report_rows, write_csv
from content import Post, PLATFORMS
from publishers import build_publisher
from scheduler import PostQueue

__version__ = "0.1.0"


def _queue(args) -> PostQueue:
    return PostQueue(args.queue)


def cmd_add(args) -> int:
    queue = _queue(args)
    post = Post(id=args.id, platform=args.platform, text=args.text,
                due_at=args.due, media_path=args.media or "")
    queue.add(post)
    print(f"Queued {post.id} for {post.platform} at {post.due_at}")
    if args.json:
        print(json.dumps({"id": post.id, "platform": post.platform, "due": post.due_at}))
    return 0


def cmd_queue(args) -> int:
    posts = _queue(args).values()
    if args.json:
        print(json.dumps([
            {"id": p.id, "platform": p.platform, "due": p.due_at,
             "text": p.text, "media": p.media_path}
            for p in posts
        ], indent=2))
        return 0
    if not posts:
        print("Queue is empty.")
        return 0
    for p in posts:
        print(f"{p.id:<16} {p.platform:<10} {p.due_at}  {p.text[:40]}")
    return 0


def cmd_publish(args) -> int:
    queue = _queue(args)
    if args.dry_run:
        queue.publish_due(lambda p: None, dry_run=True)
        return 0
    publisher = build_publisher(
        args.publisher,
        outbox=args.outbox,
        publish=None,
    )
    published = queue.publish_due(publisher.publish, dry_run=False)
    if args.json:
        print(json.dumps({
            "published": [{"id": p.id, "platform": p.platform} for p in published],
            "dry_run": args.dry_run,
        }, indent=2))
        return 0
    if not published:
        print("Nothing due; queue empty or nothing scheduled yet.")
    for p in published:
        print(f"published {p.id} -> {p.platform}")
    return 0


def cmd_analyze(args) -> int:
    rows = load_engagement_rows(args.engagements)
    stats = aggregate(rows)
    if args.csv:
        write_csv(stats, args.csv)
        print(f"CSV written: {args.csv}")
    if args.json:
        print(json.dumps({
            "posts": report_rows(rows),
            "platforms": [
                {
                    "platform": s.platform,
                    "posts": s.posts,
                    "impressions": s.impressions,
                    "likes": s.likes,
                    "shares": s.shares,
                    "comments": s.comments,
                    "clicks": s.clicks,
                    "engagement_rate": (
                        str(s.engagement_rate()) if s.engagement_rate() is not None else "n/a")
                }
                for s in stats
            ],
        }, indent=2))
        return 0
    if not rows:
        print("No engagement data.")
        return 0
    print(f"{'Platform':<12}{'posts':>6}{'imp':>9}{'eng':>6}{'clicks':>7}{'er%':>7}")
    for s in stats:
        er = s.engagement_rate()
        print(f"{s.platform:<12}{s.posts:>6}{s.impressions:>9}{s.total_engagement:>6}"
              f"{s.clicks:>7}{str(er) if er is not None else 'n/a':>7}")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="2.5_Social_Media_Scheduler_And_Analytics",
        description="Schedule social posts and analyze engagement metrics.",
    )
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    sub = parser.add_subparsers(dest="command", required=True)

    p = sub.add_parser("add", help="queue a post")
    p.add_argument("--queue", required=True, help="queue JSON file")
    p.add_argument("--id", required=True)
    p.add_argument("--platform", required=True, choices=sorted(PLATFORMS))
    p.add_argument("--text", required=True)
    p.add_argument("--due", required=True, help="ISO 8601 time, e.g. 2026-09-05T10:00:00Z")
    p.add_argument("--media", default="")
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=cmd_add)

    p = sub.add_parser("queue", help="list queued posts")
    p.add_argument("--queue", required=True)
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=cmd_queue)

    p = sub.add_parser("publish", help="publish due posts")
    p.add_argument("--queue", required=True)
    p.add_argument("--publisher", default="mock", choices=["mock", "http"])
    p.add_argument("--outbox", help="outbox log file (mock publisher)")
    p.add_argument("--dry-run", action="store_true", help="preview without publishing")
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=cmd_publish)

    p = sub.add_parser("analyze", help="compute engagement analytics")
    p.add_argument("--engagements", required=True, help="engagement JSON file")
    p.add_argument("--csv", help="optional CSV output path")
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=cmd_analyze)

    return parser


def main(argv=None) -> int:
    args = build_parser().parse_args(argv)
    try:
        return args.func(args)
    except SystemExit:
        raise
    except Exception as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
