"""Markdown changelog rendering.

Turns a sequence of parsed :class:`CommitRecord` items into a categorized
Markdown document with sections for **Features**, **Bug Fixes**,
**Breaking Changes**, and **Other** changes.

Commit descriptions, scopes, and author names are untrusted content.
Markdown rendering escapes characters that would otherwise form
unintended Markdown structure (headings, emphasis, code spans, links), so
a hostile commit message cannot inject arbitrary document structure or
malicious links into the generated CHANGELOG (OWASP A03 / Markdown
injection).
"""

from __future__ import annotations

from collections import OrderedDict

from parser import CommitRecord

_SECTION_ORDER = (
    ("breaking", "Breaking Changes"),
    ("feature", "Features"),
    ("fix", "Bug Fixes"),
    ("other", "Other"),
    ("unknown", "Uncategorized"),
)


def render_changelog(
    records: list[CommitRecord] | tuple[CommitRecord, ...],
    title: str = "Changelog",
) -> str:
    """Render a categorized Markdown changelog.

    Args:
        records: Parsed commits, newest first.
        title: Heading above the changelog.

    Returns:
        The changelog as a Markdown string (no trailing newline removed;
        the document ends with a newline).
    """
    grouped: OrderedDict[str, list[CommitRecord]] = OrderedDict()
    for name, _ in _SECTION_ORDER:
        grouped[name] = []

    for record in records:
        bucket = record.category if record.category in grouped else "unknown"
        grouped[bucket].append(record)

    lines: list[str] = [f"# {_md_inline(title)}", ""]
    has_any = False

    for name, heading in _SECTION_ORDER:
        items = grouped[name]
        if not items:
            continue
        has_any = True
        lines.append(f"## {heading}")
        lines.append("")
        for record in items:
            lines.append(_format_item(record))
        lines.append("")

    if not has_any:
        lines.append("_No changes recorded._")
        lines.append("")

    return "\n".join(lines)


def _format_item(record: CommitRecord) -> str:
    """Render a single commit as a Markdown list item."""
    description = _md_inline(record.description or record.type or "commit")
    scope = _md_inline(record.scope) if record.scope else None
    author = _md_inline(record.author) if record.author else "unknown"
    sha = record.short_sha

    text = f"* {description}"
    if scope:
        text += f" (`{_md_inline(scope)}`)"

    meta = _md_inline(f"[{sha}, {author}]")
    text += f" {meta}"

    if record.breaking_note:
        note = _md_inline(record.breaking_note)
        text += f"\n  - **Note:** {note}"
    return text


def _md_inline(text: str) -> str:
    """Escape characters that change Markdown structure.

    Quotes and backslashes are escaped first so the backslash-escape of
    the structural characters is itself safe to bake in.
    """
    escapes = {
        "\\": "\\\\",
        "`": "\\`",
        "*": "\\*",
        "_": "\\_",
        "#": "\\#",
        "[": "\\[",
        "]": "\\]",
        "<": "&lt;",
        ">": "&gt;",
        "\n": " ",
        "\r": " ",
    }
    return "".join(escapes.get(ch, ch) for ch in text)
