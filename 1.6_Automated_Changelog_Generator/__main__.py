"""Command-line interface for the Automated Changelog Generator.

Renders a categorized Markdown changelog from git conventional commits
since the last tag, and can optionally publish it as a GitHub Release.

Usage:
    python __main__.py generate --repo . --output CHANGELOG.md
    python __main__.py generate --repo ./myrepo --since v0.9.0
    python __main__.py generate --repo . --publish --tag v1.2.0

Security notes (OWASP):
- Commit messages are parsed with regex only and escaped in Markdown
  output (see render.py) to prevent Markdown injection.
- The optional GitHub publish uses a GITHUB_TOKEN env var that is never
  logged, and validates owner/repo/tag before hitting the API.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

__version__ = "0.1.0"
from github import PublishError, publish_release
from render import render_changelog
from source import RepoError, load_commits, remote_owner_repo

try:  # rich optional
    from rich.console import Console
    from rich.text import Text

    _console = Console(highlight=False, soft_wrap=True, markup=False)
    _HAS_RICH = True
except ImportError:
    _console = None
    _HAS_RICH = False


def build_parser() -> argparse.ArgumentParser:
    """Construct the CLI argument parser."""
    parser = argparse.ArgumentParser(
        prog="1.6_Automated_Changelog_Generator",
        description="Generate a categorized Markdown changelog from git "
        "conventional commits since the last tag.",
    )
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")

    sub = parser.add_subparsers(dest="command", required=True)
    sp = sub.add_parser("generate", help="Generate a changelog")
    sp.add_argument("--repo", type=Path, default=Path("."), help="Path to the git repository (default: .).")
    sp.add_argument("--since", help="Revision/tag/branch to start from (default: last tag).")
    sp.add_argument("--output", default="CHANGELOG.md", help="Output Markdown path (default: CHANGELOG.md).")
    sp.add_argument("--title", default="Changelog", help="Document title heading.")
    sp.add_argument("--json", action="store_true", help="Emit machine-readable summary (body not included).")
    sp.add_argument("--publish", action="store_true", help="Publish a GitHub Release with the generated body.")
    sp.add_argument("--tag", help="Tag name for the GitHub release (default: last resolved tag).")
    sp.add_argument("--owner", help="GitHub owner; derived from the git remote if omitted.")
    sp.add_argument("--repo-name", dest="repo_name", help="GitHub repo name; derived from the remote if omitted.")
    return parser


def main(argv: list[str] | None = None) -> int:
    """Run the CLI and return a process exit code."""
    args = build_parser().parse_args(argv)
    try:
        return _cmd_generate(args)
    except (RepoError, PublishError, OSError) as exc:
        _abort(str(exc))
        return 2


def _cmd_generate(args: argparse.Namespace) -> int:
    """Execute the generate command."""
    snapshot = load_commits(args.repo, since=args.since)

    markdown = render_changelog(snapshot.records, title=args.title)

    output = Path(args.output)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(markdown, encoding="utf-8")

    release_info = {}
    if args.publish:
        release_info = _publish(snapshot, args)

    if args.json:
        print(json.dumps({
            "output": str(output),
            "latest_tag": snapshot.latest_tag,
            "total_commits": len(snapshot.records),
            "start_revision": (args.since or snapshot.latest_tag),
            "published": bool(release_info),
            "release_url": release_info.get("html_url"),
        }, indent=2))
        return 0

    _panel(f"Changelog written to {output}")
    _line("range", "cyan", f"{args.since or snapshot.latest_tag or '(no tag)'}..HEAD")
    _line("commits", "cyan", str(len(snapshot.records)))
    if release_info:
        _line("release", "green", release_info.get("html_url", release_info.get("url", "published")))
    return 0


def _publish(snapshot, args: argparse.Namespace) -> dict:
    """Publish the changelog as a GitHub release, if configured."""
    tag = args.tag or snapshot.latest_tag
    if not tag:
        raise PublishError("No tag to release; pass --tag or ensure a git tag exists")

    owner, repo_name = args.owner, args.repo_name
    if not owner or not repo_name:
        derived = remote_owner_repo(args.repo)
        if derived is None:
            raise PublishError("Cannot determine GitHub owner/repo from the remote; pass --owner/--repo-name")
        owner, repo_name = derived

    body = (Path(args.output).read_text(encoding="utf-8") if Path(args.output).exists()
            else render_changelog(snapshot.records, title=args.title))
    return publish_release(body=body, tag=tag, owner=owner, repo=repo_name)


# --------------------------------------------------------------------------
# output helpers (rich with plain-text fallback)
# --------------------------------------------------------------------------


def _panel(message: str) -> None:
    if _HAS_RICH:
        _console.print(Text(message, style="bold cyan"))
    else:
        print(message)


def _line(label: str, style: str, detail: str) -> None:
    if _HAS_RICH:
        _console.print(Text.assemble(("  ", None), (label, style), (" ", None), detail))
    else:
        print(f"  {label}  {detail}")


def _abort(message: str) -> None:
    print(f"1.6_Automated_Changelog_Generator: error: {message}", file=sys.stderr)


if __name__ == "__main__":
    raise SystemExit(main())
