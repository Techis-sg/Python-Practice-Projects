"""Conventional Commit message parsing.

Commit messages are untrusted input (they arrive from potentially many
contributors). Parsing treats them strictly as *data*: regular expression
matching only, never execution. Helpers here are pure functions that turn
a commit message string into a structured :class:`CommitRecord`.

Handles the Conventional Commits v1.0.0 forms:

* ``type: description``
* ``type(scope): description``
* ``type(scope)!: description`` (the ``!`` marks a breaking change)
* ``type!: description``

A ``BREAKING CHANGE:`` footer in the body also marks a breaking change.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, replace

# Full conventional-commit header: type(scope)!: description
_HEADER_RE = re.compile(
    r"^(?P<type>[a-zA-Z][a-zA-Z0-9_]*)"          # type
    r"(?:\((?P<scope>[^()]*)\))?"                 # optional (scope)
    r"(?P<bang>!)?"                               # optional breaking ! (before colon)
    r":[ \t]?(?P<description>.+)$",               # : description
)

# The recognized breaking-change footer.
_BREAKING_FOOTER_RE = re.compile(r"^\s*BREAKING[ -]CHANGE\s*:\s?(.*)$", re.MULTILINE)

# Conventional types mapped to changelog sections.
_FEATURE_TYPES = {"feat", "feature", "add"}
_FIX_TYPES = {"fix", "bugfix", "bug", "hotfix", "patch"}
# These map to a generic "other" bucket rather than the three main ones.
_OTHER_TYPES = {
    "chore", "style", "refactor", "test", "tests", "docs", "perf",
    "build", "ci", "revert", "improve", "misc",
}


@dataclass(frozen=True)
class CommitRecord:
    """A parsed conventional commit.

    Attributes:
        sha: Full commit hash.
        short_sha: Abbreviated commit hash.
        author: Commit author name.
        type: Conventional commit type (lower-cased).
        scope: Optional scope (without parentheses).
        description: The subject after the ``: ``.
        body: The remainder of the message after the header line.
        breaking: Whether the commit introduces a breaking change.
        breaking_note: Parsed text from a ``BREAKING CHANGE`` footer.
        category: Changelog section: ``"feature"``, ``"fix"``,
            ``"breaking"``, ``"other"``, or ``"unknown"``.
    """

    sha: str
    short_sha: str
    author: str
    type: str = ""
    scope: str = ""
    description: str = ""
    body: str = ""
    breaking: bool = False
    breaking_note: str = ""
    category: str = ""


def parse_commit(sha: str, short_sha: str, author: str, message: str) -> CommitRecord:
    """Parse a commit message into a :class:`CommitRecord`.

    Non-conventional messages are still represented (with an empty type)
    so no commit is silently lost; they fall into the "unknown" bucket.

    Args:
        sha: Full commit hash.
        short_sha: Abbreviated hash.
        author: Author display name.
        message: Raw commit message.

    Returns:
        A populated :class:`CommitRecord`.
    """
    lines = message.splitlines()
    header = lines[0] if lines else ""
    body = "\n".join(lines[1:]).strip()

    record = CommitRecord(sha=sha, short_sha=short_sha, author=author)

    match = _HEADER_RE.match(header)
    if match:
        record = replace(
            record,
            type=match.group("type").lower(),
            scope=(match.group("scope") or "").strip(),
            description=match.group("description").strip(),
            body=body,
            breaking=bool(match.group("bang")),
        )
    else:
        record = replace(record, description=header.strip(), body=body)

    footer = _BREAKING_FOOTER_RE.search(body)
    if footer:
        record = replace(record, breaking=True, breaking_note=footer.group(1).strip())

    return _categorize(record)


def _categorize(record: CommitRecord) -> CommitRecord:
    """Assign a changelog category to a parsed record.

    Breaking changes win; otherwise features and fixes split; everything
    else is bucketed as "other" (recognized types) or "unknown".
    """
    category = "unknown"
    if record.breaking:
        category = "breaking"
    elif record.type in _FEATURE_TYPES:
        category = "feature"
    elif record.type in _FIX_TYPES:
        category = "fix"
    elif record.type in _OTHER_TYPES:
        category = "other"
    return replace(record, category=category)
