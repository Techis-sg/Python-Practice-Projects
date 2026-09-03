"""Publishers for social posts.

A small :class:`Publisher` abstraction lets the scheduler post through
different backends:

* :class:`MockPublisher` — offline; records each published post to a JSON
  "outbox" log that :mod:`analytics` consumes. Used for testing and when
  no live API credentials are available.
* :class:`HttpPublisher` — production seam for a social API; requires a
  token via env and a generic "publish" callable. Fails fast and clearly
  when credentials are absent.

Only platform allowlisted in :mod:`content` is accepted; a platform can
never select a URL/path or credential dynamically (A03 injection, A02
secrets).
"""

from __future__ import annotations

import json
import os
import time
from abc import ABC, abstractmethod
from datetime import datetime, timezone

from content import Post


class Publisher(ABC):
    """Publish a social post to a platform."""

    @abstractmethod
    def publish(self, post: Post) -> str:
        """Publish ``post``.

        Returns:
            A platform-side identifier for the published post.
        """
        raise NotImplementedError


class MockPublisher(Publisher):
    """Offline publisher that logs to an outbox JSON file.

    Args:
        outbox: Path to the outbox log file.
    """

    def __init__(self, outbox: str) -> None:
        self.outbox = outbox

    def publish(self, post: Post) -> str:
        record = {
            "post_id": post.id,
            "platform": post.platform,
            "text": post.text,
            "media_path": post.media_path,
            "published_at": datetime.now(timezone.utc).isoformat(),
        }
        rows = []
        if os.path.exists(self.outbox):
            with open(self.outbox, "r", encoding="utf-8") as fh:
                rows = json.load(fh)
        rows.append(record)
        _atomic_write(self.outbox, json.dumps(rows, indent=2))
        return f"mock-{post.id}"


class HttpPublisher(Publisher):
    """Generic HTTP publisher used to wrap a real social API.

    Args:
        publish: A callable ``fn(token, post) -> platform_id`` that
            performs the actual API call. Injected so the tool stays
            decoupled from any single vendor SDK.
    """

    def __init__(self, publish, token: str | None = None) -> None:
        self._publish = publish
        self.token = token or os.environ.get("SOCIAL_API_TOKEN")

    def publish(self, post: Post) -> str:
        if not self.token:
            raise ValueError(
                "SOCIAL_API_TOKEN missing; pass a token or use the 'mock' publisher"
            )
        return self._publish(self.token, post)


def build_publisher(name: str, outbox: str | None = None, publish=None) -> Publisher:
    """Factory for a publisher by name.

    Args:
        name: ``"mock"`` (offline) or ``"http"``.
        outbox: Outbox path (mock only).
        publish: Publish callable (http only).

    Returns:
        A :class:`Publisher`.
    """
    if name == "mock":
        if not outbox:
            raise ValueError("mock publisher requires --outbox")
        return MockPublisher(outbox)
    if name == "http":
        if publish is None:
            raise ValueError("http publisher requires a 'publish' callable")
        return HttpPublisher(publish)
    raise ValueError(f"unknown publisher: {name!r}")


def _atomic_write(path: str, content: str) -> None:
    import tempfile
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
