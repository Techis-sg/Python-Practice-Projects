"""Optional GitHub Releases API integration.

Publishes the generated changelog body as a GitHub Release using the
GitHub REST API. This integration is strictly optional and off by
default: it only runs when the user explicitly passes ``--publish`` and
provides a ``GITHUB_TOKEN``.

Security notes (OWASP):

* The token is read from the ``GITHUB_TOKEN`` environment variable only,
  is never written to files or logs, and is used solely as a Bearer
  credential to the GitHub API.
* The changelog body is sent as JSON via ``json.dumps`` (proper escaping);
  it is never interpolated into a URL or shell.
* Release tags are validated to be safe (no path/octet sequences) before
  being embedded in the API path.
"""

from __future__ import annotations

import json
import os
import re
import urllib.error
import urllib.request

# Validate {owner}/{repo} and tag components: letters/digits/._- only.
_COMPONENT_RE = re.compile(r"^[A-Za-z0-9._-]+$")

_API_ENDPOINT = "https://api.github.com/repos/{owner}/{repo}/releases"


class PublishError(Exception):
    """Raised when a GitHub release cannot be created."""


def publish_release(
    body: str,
    tag: str,
    owner: str,
    repo: str,
    token: str | None = None,
    name: str | None = None,
) -> dict:
    """Create a GitHub Release with ``body`` for ``tag``.

    Args:
        body: Release notes (the generated changelog).
        tag: Version tag for the release.
        owner: Repository owner (user or org).
        repo: Repository name.
        token: GitHub personal access token. Defaults to
            ``os.environ["GITHUB_TOKEN"]``.
        name: Optional release name; defaults to ``tag``.

    Returns:
        The parsed JSON response from the API.

    Raises:
        PublishError: On missing config, invalid components, network
            errors, or a non-2xx API response.
    """
    token = token if token is not None else os.environ.get("GITHUB_TOKEN", "")
    if not token:
        raise PublishError(
            "GITHUB_TOKEN not set; cannot publish a GitHub release"
        )
    _validate_component(owner, "owner")
    _validate_component(repo, "repo")
    _validate_component(tag, "tag")

    payload = json.dumps({
        "tag_name": tag,
        "name": name or tag,
        "body": body,
        "draft": False,
        "prerelease": False,
    }).encode("utf-8")

    url = _API_ENDPOINT.format(owner=owner, repo=repo)
    request = urllib.request.Request(
        url,
        data=payload,
        method="POST",
        headers={
            "Authorization": f"Bearer {token}",
            "Accept": "application/vnd.github+json",
            "Content-Type": "application/json",
        },
    )

    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            return json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")[:500]
        raise PublishError(f"GitHub API {exc.code}: {detail}") from exc
    except (urllib.error.URLError, TimeoutError) as exc:
        raise PublishError(f"Network error publishing release: {exc}") from exc


def _validate_component(value: str, label: str) -> None:
    """Reject values that could break out of the API path (OWASP A01)."""
    if not _COMPONENT_RE.match(value or ""):
        raise PublishError(f"Invalid {label} for GitHub API: {value!r}")
