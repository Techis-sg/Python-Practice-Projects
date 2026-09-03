"""Keyword/topic classification of feed items.

Assigns a list of topics to each item based on keyword rules. Rules are a
plain mapping of topic -> keyword list; matching is case-insensitive on
normalized word boundaries. This is a business-logic categorizer, not a
bundle of executable content — keywords are matched as data and never
interpreted as markup or code.
"""

from __future__ import annotations

import re

from fetch import FeedItem

# Default rules: topic -> keywords (case-insensitive, whole-word).
DEFAULT_TOPICS: dict[str, tuple[str, ...]] = {
    "AI & ML": ("ai", "machine learning", "neural", "llm", "model"),
    "Security": ("security", "breach", "vulnerability", "malware", "ransomware"),
    "Business": ("funding", "revenue", "acquisition", "ipo", "series a", "series b", "startup"),
    "Python": ("python", "django", "flask", "pandas"),
    "Cloud & Infra": ("cloud", "aws", "kubernetes", "docker", "infrastructure"),
}


def categorize(items: list[FeedItem], topics: dict[str, tuple[str, ...]] | None = None) -> list[FeedItem]:
    """Attach matching topics to each item and return new items.

    Args:
        items: Items to classify.
        topics: Optional topic rules overriding :data:`DEFAULT_TOPICS`.

    Returns:
        New :class:`FeedItem` instances with a ``topics`` tuple set.
    """
    rules = topics or DEFAULT_TOPICS
    compiled = {topic: [_word_re(k) for k in keywords] for topic, keywords in rules.items()}
    result: list[FeedItem] = []
    for item in items:
        haystack = f"{item.title} {item.summary}".lower()
        matched = tuple(topic for topic, regexes in compiled.items() if any(r.search(haystack) for r in regexes))
        result.append(FeedItem(
            title=item.title, link=item.link, summary=item.summary,
            published=item.published, source=item.source, topics=matched,
        ))
    return result


def _word_re(keyword: str) -> re.Pattern:
    """Compile a whole-word regex for ``keyword``."""
    return re.compile(rf"\b{re.escape(keyword.lower())}\b")
