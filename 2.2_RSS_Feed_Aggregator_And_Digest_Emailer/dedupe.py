"""Feed item deduplication across feeds and across runs.

Duplicates are detected by a normalized link (preferred) or normalized
title. A persisted "seen" store (a small JSON state file) lets the digest
skip items that were already included in a previous run, so a scheduled
digest only ever reports new items.

State is stored as a JSON object mapping a stable key to a timestamp; it
is written atomically (write-temp-then-rename) so a crash mid-write
cannot corrupt the seen set. The file holds no secrets.
"""

from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path

from fetch import FeedItem

_WS_RE = re.compile(r"\s+")


def dedupe(items: list[FeedItem]) -> list[FeedItem]:
    """Remove duplicate items within a single batch (by link, else title).

    Args:
        items: All fetched items.

    Returns:
        Items with duplicates removed, preserving first-seen order.
    """
    seen: set[str] = set()
    result: list[FeedItem] = []
    for item in items:
        key = _identity_key(item)
        if key in seen:
            continue
        seen.add(key)
        result.append(item)
    return result


class SeenStore:
    """Persist identifiers of previously-emitted items.

    Args:
        path: Location of the JSON state file.
    """

    def __init__(self, path: Path):
        self._path = Path(path)

    def load(self) -> set[str]:
        """Return the set of previously-seen identity keys."""
        if not self._path.is_file():
            return set()
        try:
            data = json.loads(self._path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return set()
        return set(data) if isinstance(data, list) else set()

    def mark_seen(self, items: list[FeedItem]) -> None:
        """Persist the identity keys of ``items`` to the state file."""
        keys = [k for item in items for k in (_identity_key(item),) if k]
        if not keys:
            return
        self._path.parent.mkdir(parents=True, exist_ok=True)
        merged = self.load()
        merged.update(keys)
        self._atomic_write(sorted(merged))

    def _atomic_write(self, keys: list[str]) -> None:
        tmp = self._path.with_suffix(self._path.suffix + ".tmp")
        tmp.write_text(json.dumps(keys, ensure_ascii=False), encoding="utf-8")
        tmp.replace(self._path)


def _identity_key(item: FeedItem) -> str:
    """Return a stable dedupe key preferring link, then title."""
    link = item.link.strip().lower()
    if link:
        return "link:" + link
    title = _WS_RE.sub(" ", item.title.lower()).strip()
    if title:
        return "title:" + hashlib.sha256(title.encode("utf-8")).hexdigest()
    return "nolink:" + hashlib.sha256(item.source.encode("utf-8")).hexdigest()
