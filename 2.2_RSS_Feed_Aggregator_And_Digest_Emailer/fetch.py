"""RSS/Atom feed fetching.

Fetches and parses RSS 2.0 / Atom feeds with ``feedparser`` and flattens
them into the project's own :class:`FeedItem` model.

Feed content is untrusted third-party HTML. ``feedparser`` only parses;
it does not execute or render anything (no script execution), and we
extract plain text from summaries before we ever put it into an email.
No feed value is ever evaluated as markup, code, or a URL to open.

Feeds may be given as HTTP(S) URLs or as local file paths (the local form
is used for offline testing and air-gapped operation).
"""

from __future__ import annotations

import html
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable


@dataclass(frozen=True)
class FeedItem:
    """A single feed entry.

    Attributes:
        title: Entry title (plain text).
        link: Entry URL.
        summary: Entry summary/description as plain text.
        published: ISO ``YYYY-MM-DD HH:MM`` string, or empty if unknown.
        source: Display name of the feed that produced this entry.
        topics: Classification topics (populated by the categorizer).
    """

    title: str
    link: str
    summary: str = ""
    published: str = ""
    source: str = ""
    topics: tuple[str, ...] = ()


class FetchError(Exception):
    """Raised when a feed cannot be fetched or parsed."""


def fetch_feeds(feeds: Iterable[str]) -> list[FeedItem]:
    """Fetch each feed (URL or local path) and flatten entries.

    Args:
        feeds: Feed URLs or local file paths.

    Returns:
        A list of :class:`FeedItem`, in feed order.

    Raises:
        FetchError: If any feed fails to load/parse.
    """
    items: list[FeedItem] = []
    for source in feeds:
        items.extend(_fetch_one(source))
    return items


def _fetch_one(source: str) -> list[FeedItem]:
    """Fetch and parse a single feed source."""
    if source.lower().startswith(("http://", "https://")):
        try:
            import feedparser
            import socket
            parsed = feedparser.parse(source)
        except (OSError, socket.error, ValueError) as exc:  # pragma: no cover - network
            raise FetchError(f"Cannot fetch feed {source}: {exc}") from exc
        source_name = getattr(parsed.feed, "title", "") or source
    else:
        path = Path(source)
        if not path.is_file():
            raise FetchError(f"Feed file not found: {source}")
        import feedparser
        parsed = feedparser.parse(path.read_bytes())
        source_name = getattr(parsed.feed, "title", "") or path.name

    if getattr(parsed, "bozo", 0) and not parsed.entries:
        raise FetchError(f"Feed {source} is malformed (no entries parsed)")

    return [_to_item(e, source_name) for e in parsed.entries]


def _to_item(entry, source_name: str) -> FeedItem:
    """Convert a feedparser entry to a :class:`FeedItem`."""
    title = _plain(entry.get("title", "")) or "(untitled)"
    link = str(entry.get("link", "") or "").strip()
    summary = _plain(entry.get("summary", ""))
    published = _format_published(entry.get("published_parsed"))
    return FeedItem(title=title, link=link, summary=summary, published=published, source=source_name)


def _format_published(struct_time) -> str:
    """Format a parsed time tuple as ``YYYY-MM-DD HH:MM``, or ''."""
    if not struct_time:
        return ""
    try:
        return f"{struct_time.tm_year:04d}-{struct_time.tm_mon:02d}-{struct_time.tm_mday:02d} " \
               f"{struct_time.tm_hour:02d}:{struct_time.tm_min:02d}"
    except (AttributeError, ValueError):
        return ""


_TAG_RE = re.compile(r"<[^>]+>")
_WS_RE = re.compile(r"\s+")


def _plain(text: str) -> str:
    """Strip HTML tags & entities from untrusted summary/title text."""
    text = html.unescape(text or "")
    text = _TAG_RE.sub(" ", text)
    return _WS_RE.sub(" ", text).strip()
