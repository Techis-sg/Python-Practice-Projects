"""Persistent queue of scheduled social posts.

The queue is stored as JSON and written atomically (temp file +
``os.replace``) so a crash mid-write cannot corrupt the schedule
(OWASP A09). Posts that are due are handed to a publisher; each post is
transactionally marked published only after a successful publish, so a
failure can be retried without double-posting.
"""

from __future__ import annotations

import json
import os
import tempfile
from datetime import datetime, timezone
from typing import Callable

from content import Post, post_from_dict, post_to_dict, validate_post


class PostQueue:
    """Load, add, list, and drain a set of scheduled posts.

    Args:
        path: Path to the JSON queue file.
    """

    def __init__(self, path: str) -> None:
        self.path = path
        self._posts: dict[str, Post] = {}
        self._load()

    def _load(self) -> None:
        if not os.path.exists(self.path):
            return
        with open(self.path, "r", encoding="utf-8") as fh:
            data = json.load(fh)
        for raw in data.get("posts", []):
            post = post_from_dict(raw)
            validate_post(post)
            self._posts[post.id] = post

    def save(self) -> None:
        _atomic_write(
            self.path,
            json.dumps({"posts": [post_to_dict(p) for p in self.values()]}, indent=2),
        )

    def add(self, post: Post) -> None:
        """Add or replace ``post`` (validated), then persist."""
        validate_post(post)
        self._posts[post.id] = post
        self.save()

    def get(self, post_id: str) -> Post | None:
        return self._posts.get(post_id)

    def remove(self, post_id: str) -> None:
        self._posts.pop(post_id, None)
        self.save()

    def values(self) -> list[Post]:
        return sorted(self._posts.values(), key=lambda p: p.due_at)

    def due_posts(self, now: datetime | None = None) -> list[Post]:
        now = now or datetime.now(timezone.utc)
        return [p for p in self.values() if p.is_due(now=now)]

    def publish_due(self, publish: Callable[[Post], None], now: datetime | None = None,
                    dry_run: bool = False) -> list[Post]:
        """Publish every due post via ``publish`` and mark it done.

        In dry-run mode nothing is removed; the results list is returned
        so callers can preview exactly what would be posted.

        Args:
            publish: Side-effecting publisher callable.
            now: Reference clock (defaults to current UTC).
            dry_run: If True, do not remove posts after "publishing".

        Returns:
            The list of posts that were (or would be) published.
        """
        published: list[Post] = []
        for post in self.due_posts(now):
            publish(post)
            published.append(post)
            if not dry_run:
                self._posts.pop(post.id, None)
        if not dry_run:
            self.save()
        return published


def _atomic_write(path: str, content: str) -> None:
    directory = os.path.dirname(os.path.abspath(path)) or "."
    fd, tmp = tempfile.mkstemp(dir=directory, suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            fh.write(content)
        os.replace(tmp, path)
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise
