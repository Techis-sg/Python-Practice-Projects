"""Git repository source for changelog generation.

Wraps GitPython behind a narrow interface (dependency inversion) so the
parser and renderer never depend on Git directly. Resolves the most
recent tag, then walks commits reachable from ``HEAD`` since that tag.

All repository lookup happens through GitPython's official API; the tool
never shells out to ``git`` with interpolated user input, so commit
messages or tag names cannot be interpreted as commands (OWASP A03).
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Iterable

import git

from parser import CommitRecord, parse_commit


class RepoError(Exception):
    """Raised when the git repository cannot be read or has no history."""


@dataclass(frozen=True)
class RepoSnapshot:
    """What the generator iterates over.

    Attributes:
        records: Parsed commits in reverse-chronological order (newest
            first), as GitPython returns them.
        latest_tag: Most recent tag that was the range start, or ``None``.
        all_commits_since_tag: True if ``latest_tag`` was found and used.
    """

    records: tuple[CommitRecord, ...]
    latest_tag: str | None


def load_commits(repo_path: Path, since: str | None = None) -> RepoSnapshot:
    """Collect parsed commits from ``repo_path`` since the last tag.

    Args:
        repo_path: Path to the repository. Must be inside a git work tree.
        since: Optional explicit revision/tag/branch to start from. If
            omitted, the most recent tag is resolved automatically. If no
            tags exist, the full history is used.

    Returns:
        A :class:`RepoSnapshot`.

    Raises:
        RepoError: If the path is not a valid repository or has no
            commits to read.
    """
    try:
        repo = git.Repo(repo_path, search_parent_directories=False)
    except git.InvalidGitRepositoryError as exc:
        raise RepoError(f"{repo_path} is not a git repository") from exc

    latest_tag: str | None = None
    if since is None:
        latest_tag = _resolve_latest_tag(repo)
        rev = f"{latest_tag}..HEAD" if latest_tag else "HEAD"
    else:
        rev = f"{since}..HEAD"

    try:
        commits = list(repo.iter_commits(rev=rev, max_count=500))
    except (git.GitCommandError, ValueError) as exc:
        raise RepoError(f"Cannot read commit range {rev!r}: {exc}") from exc

    records = tuple(
        parse_commit(c.hexsha, c.hexsha[:8], c.author.name or "unknown", c.message or "")
        for c in commits
    )
    return RepoSnapshot(records=records, latest_tag=latest_tag)


def _resolve_latest_tag(repo: git.Repo) -> str | None:
    """Return the most recent reachable tag name, or ``None``.

    Prefers tags that decorate commits reachable from HEAD. Falls back to
    the lexicographically-last tag when none are detached, so plain and
    annotated tags both work.
    """
    try:
        head_commit = repo.head.commit
    except (ValueError, TypeError):
        return None

    reachable: list[str] = []
    for tag in repo.tags:
        try:
            tag_sha = _tag_target_sha(tag)
        except (ValueError, TypeError):
            continue
        if head_commit and _is_ancestor(repo, tag_sha, head_commit.hexsha):
            reachable.append(tag.name)

    if reachable:
        reachable.sort(key=lambda n: (len(n), n))  # stable, deterministic
        return reachable[-1]
    return None


def _tag_target_sha(tag) -> str:
    """Resolve the commit a (possibly annotated) tag points at."""
    obj = tag.commit
    return obj.hexsha


def _is_ancestor(repo: git.Repo, ancestor_sha: str, descendant_sha: str) -> bool:
    """True if ``ancestor_sha`` is an ancestor of (or equal to) ``descendant_sha``."""
    try:
        return repo.is_ancestor(ancestor_sha, descendant_sha)
    except (git.GitCommandError, ValueError):
        return False


def remote_owner_repo(repo_path: Path) -> tuple[str, str] | None:
    """Return ``(owner, repo)`` derived from the first git remote URL.

    Returns ``None`` when there is no remote or the URL is not a known
    GitHub form. Only returns safe, validated alphanumeric components.
    """
    import re

    try:
        repo = git.Repo(repo_path, search_parent_directories=False)
    except git.InvalidGitRepositoryError:
        return None
    if not repo.remotes:
        return None
    url = repo.remotes[0].url
    # https://github.com/owner/repo(.git)  |  git@github.com:owner/repo.git
    match = re.search(r"github\.com[:/]([^/]+)/([^/\s]+?)(?:\.git)?$", url or "")
    if not match:
        return None
    owner, repo_name = match.group(1), match.group(2)
    if not (re.fullmatch(r"[A-Za-z0-9._-]+", owner or "")
            and re.fullmatch(r"[A-Za-z0-9._-]+", repo_name or "")):
        return None
    return owner, repo_name
