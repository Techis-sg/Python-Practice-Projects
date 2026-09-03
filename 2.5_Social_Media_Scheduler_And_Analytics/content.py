"""Content model and validation for scheduled social posts.

Post text and any media caption are untrusted input. They are validated
against per-platform length limits and sanitized (single-line) so they
can never inject into an API request payload, a file path, or a report
(OWASP A03 — injection).
"""

from __future__ import annotations

import re
from dataclasses import dataclass, asdict, field
from datetime import datetime, timezone

# Allowlisted platforms (slug -> display). Never build a path/URL/API
# target dynamically from user input; platform is validated against this.
PLATFORMS = {
    "x": "X (Twitter)",
    "instagram": "Instagram",
    "facebook": "Facebook",
    "linkedin": "LinkedIn",
    "tiktok": "TikTok",
}

# Per-platform text limits in characters.
CHAR_LIMITS = {
    "x": 280,
    "instagram": 2200,
    "facebook": 63206,
    "linkedin": 3000,
    "tiktok": 2200,
}

_TIME_RE = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}(:\d{2})?(Z|[+-]\d{2}:\d{2})?$")


@dataclass
class Post:
    """A scheduled social media post.

    Attributes:
        id: Stable, user-assigned unique id.
        platform: Allowlisted platform slug (see :data:`PLATFORMS`).
        text: Post body.
        due_at: ISO 8601 publish time.
        media_path: Optional path to an image/video to attach.
    """

    id: str
    platform: str
    text: str
    due_at: str
    media_path: str = ""

    def __post_init__(self) -> None:
        self.id = self.id.strip()
        self.platform = self.platform.strip().lower()
        self.text = _one_line(self.text)
        self.due_at = self.due_at.strip()
        self.media_path = self.media_path.strip()
        _validate(self)

    def is_due(self, now: datetime) -> bool:
        due = _parse_utc(self.due_at)
        return due <= now


def validate_post(post: Post) -> None:
    """Validate a :class:`Post`, raising ``ValueError`` on any violation."""
    _validate(post)


def _validate(post: Post) -> None:
    if not post.id:
        raise ValueError("post id is required")
    if post.platform not in PLATFORMS:
        raise ValueError(f"unknown platform {post.platform!r}; allowed {sorted(PLATFORMS)}")
    limit = CHAR_LIMITS[post.platform]
    if len(post.text) > limit:
        raise ValueError(f"text exceeds {limit} chars for {post.platform}")
    if not _TIME_RE.match(post.due_at):
        raise ValueError(
            f"due_at must be ISO 8601 like YYYY-MM-DDTHH:MM:SSZ, got {post.due_at!r}"
        )
    _parse_utc(post.due_at)  # ensure it is a real, parseable time


def post_to_dict(post: Post) -> dict:
    return asdict(post)


def post_from_dict(data: dict) -> Post:
    return Post(
        id=data.get("id", ""),
        platform=data.get("platform", ""),
        text=data.get("text", ""),
        due_at=data.get("due_at", ""),
        media_path=data.get("media_path", ""),
    )


def _one_line(value: str) -> str:
    """Collapse runs of whitespace (incl. newlines) into a single space."""
    return " ".join((value or "").split())


def _parse_utc(value: str) -> datetime:
    """Parse an ISO time to an aware UTC ``datetime``."""
    text = value.strip()
    if text.endswith("Z"):
        text = text[:-1] + "+00:00"
    dt = datetime.fromisoformat(text)
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)
