"""Digest rendering.

Builds a daily/weekly digest email body from feed items, grouped by
topic. Two formats are produced:

* **Plain text** (the MIME ``text/plain`` part).
* **HTML** (the MIME ``text/html`` part).

Feed titles, links, and summaries are untrusted third-party content.
The HTML renderer escapes every user-derived fragment (``_esc``) so a
hostile feed cannot inject scripts/markup into the email (OWASP A03 —
XSS via email HTML). Links are output as ``href`` attributes whose value
is itself HTML-escaped.
"""

from __future__ import annotations

import html

from fetch import FeedItem


def build_digest(items: list[FeedItem], title: str = "Your Daily Digest") -> tuple[str, str]:
    """Return ``(plain_text, html)`` for ``items`` grouped by topic.

    Args:
        items: Deduplicated, categorized items (newest first).
        title: Digest heading.

    Returns:
        A (plain_text, html) tuple ready for a multipart email.
    """
    grouped: dict[str, list[FeedItem]] = {}
    for item in items:
        bucket = item.topics[0] if item.topics else "Other"
        grouped.setdefault(bucket, []).append(item)

    # Order sections: topics that have items, then Other, deterministic.
    sections = sorted(grouped.keys(), key=lambda t: (t == "Other", t.lower()))

    plain = [f"{title}", "=" * len(title), ""]
    for section in sections:
        plain.append(f"## {section}")
        plain.append("")
        for it in grouped[section]:
            plain.append(f"- {it.title}")
            if it.summary:
                plain.append(f"    {it.summary[:200]}")
            if it.link:
                plain.append(f"    {it.link}")
        plain.append("")
    if not items:
        plain.append("No new items in this digest.")

    html_parts = [f"<h1>{_esc(title)}</h1>"]
    for section in sections:
        html_parts.append(f"<h2>{_esc(section)}</h2><ul>")
        for it in grouped[section]:
            title_text = _esc(it.title)
            link = _esc(it.link)
            summary = _esc(it.summary[:200])
            item_html = f"<li><a href=\"{link}\">{title_text}</a>"
            if summary:
                item_html += f"<br/><small>{summary}</small>"
            item_html += "</li>"
            html_parts.append(item_html)
        html_parts.append("</ul>")
    if not items:
        html_parts.append("<p><em>No new items in this digest.</em></p>")
    html_parts.append("")

    return "\n".join(plain), "\n".join(html_parts)


def _esc(text: str) -> str:
    """HTML-escape untrusted text for email HTML output."""
    return html.escape(text or "", quote=True)
