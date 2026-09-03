"""Engagement analytics over published posts.

Reads engagement records (one JSON list; each row keyed by ``post_id``
with per-metric counters) and produces aggregated metrics:

* per-post totals and engagement metrics,
* per-platform aggregates,
* a report as plain text, JSON, and optional CSV (via pandas).

All figures use ``Fraction``/``Decimal``-style exact arithmetic via the
:mod:`decimal` module to avoid float drift, and all output is rendered as
inert data (no markup interpreted).
"""

from __future__ import annotations

import csv
import json
import os
from dataclasses import dataclass, field
from decimal import Decimal, ROUND_HALF_UP


@dataclass
class EngagementRow:
    """A single engagement record for one published post.

    Attributes:
        post_id: Identifier of the post.
        platform: Platform slug.
        impressions: Times the post was shown.
        likes: Likes/reactions.
        shares: Shares/reposts/retweets.
        comments: Comments/replies.
        clicks: Link clicks / profile visits.
    """

    post_id: str
    platform: str
    impressions: int = 0
    likes: int = 0
    shares: int = 0
    comments: int = 0
    clicks: int = 0

    @property
    def total_engagement(self) -> int:
        return self.likes + self.shares + self.comments + self.clicks

    def engagement_rate(self) -> Decimal | None:
        """Engagements / impressions, or None when impressions is 0."""
        if self.impressions <= 0:
            return None
        return (Decimal(self.total_engagement) / Decimal(self.impressions) * 100).quantize(
            Decimal("0.01"), rounding=ROUND_HALF_UP
        )

    def ctr(self) -> Decimal | None:
        """Clicks / impressions as a percentage, or None when 0 impressions."""
        if self.impressions <= 0:
            return None
        return (Decimal(self.clicks) / Decimal(self.impressions) * 100).quantize(
            Decimal("0.01"), rounding=ROUND_HALF_UP
        )


@dataclass
class PlatformStats:
    """Aggregates for one platform.

    Attributes:
        platform: Platform slug.
        posts: Number of posts with engagement data.
        impressions, likes, shares, comments, clicks: Totals.
    """

    platform: str
    posts: int = 0
    impressions: int = 0
    likes: int = 0
    shares: int = 0
    comments: int = 0
    clicks: int = 0

    @property
    def total_engagement(self) -> int:
        return self.likes + self.shares + self.comments + self.clicks

    def engagement_rate(self) -> Decimal | None:
        if self.impressions <= 0:
            return None
        return (Decimal(self.total_engagement) / Decimal(self.impressions) * 100).quantize(
            Decimal("0.01"), rounding=ROUND_HALF_UP
        )


def load_engagement_rows(path: str) -> list[EngagementRow]:
    """Load engagement records from ``path`` (JSON list)."""
    if not os.path.exists(path):
        return []
    with open(path, "r", encoding="utf-8") as fh:
        data = json.load(fh)
    rows = []
    for raw in data:
        rows.append(EngagementRow(
            post_id=str(raw.get("post_id", "")),
            platform=str(raw.get("platform", "")),
            impressions=int(raw.get("impressions", 0)),
            likes=int(raw.get("likes", 0)),
            shares=int(raw.get("shares", 0)),
            comments=int(raw.get("comments", 0)),
            clicks=int(raw.get("clicks", 0)),
        ))
    return rows


def aggregate(rows: list[EngagementRow]) -> list[PlatformStats]:
    """Aggregate rows into per-platform stats."""
    by_platform: dict[str, PlatformStats] = {}
    for row in rows:
        stats = by_platform.setdefault(row.platform, PlatformStats(platform=row.platform))
        stats.posts += 1
        stats.impressions += row.impressions
        stats.likes += row.likes
        stats.shares += row.shares
        stats.comments += row.comments
        stats.clicks += row.clicks
    return [by_platform[k] for k in sorted(by_platform)]


def report_rows(rows: list[EngagementRow]) -> list[dict]:
    """Return per-post rows as JSON-friendly dicts (inert data)."""
    out = []
    for r in rows:
        out.append({
            "post_id": r.post_id,
            "platform": r.platform,
            "impressions": r.impressions,
            "likes": r.likes,
            "shares": r.shares,
            "comments": r.comments,
            "clicks": r.clicks,
            "engagement_rate": _fmt(r.engagement_rate()),
            "ctr": _fmt(r.ctr()),
        })
    return out


def write_csv(rows: list[PlatformStats], path: str) -> None:
    """Write platform aggregates to a CSV file."""
    with open(path, "w", newline="", encoding="utf-8") as fh:
        writer = csv.writer(fh)
        writer.writerow(["platform", "posts", "impressions", "likes", "shares",
                         "comments", "clicks", "engagement_rate"])
        for s in rows:
            writer.writerow([
                s.platform, s.posts, s.impressions, s.likes, s.shares,
                s.comments, s.clicks, _fmt(s.engagement_rate()),
            ])


def _fmt(value: Decimal | None) -> str:
    return "n/a" if value is None else str(value)
