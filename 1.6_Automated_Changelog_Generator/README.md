# Automated Changelog Generator

Project 1.6 — parse git commit history (Conventional Commits) since the
last tag and auto-generate a **categorized Markdown changelog** (features,
bug fixes, breaking changes), with optional GitHub Releases publishing.

## What it does

1. Resolves the most recent git tag reachable from `HEAD`.
2. Walks commits in `last_tag..HEAD` via GitPython.
3. Parses each message as a Conventional Commit (`type(scope)!: desc`),
   detecting breaking changes via both the `!` marker and a
   `BREAKING CHANGE:` footer.
4. Groups commits into **Features**, **Bug Fixes**, **Breaking Changes**,
   **Other**, and **Uncategorized**.
5. Renders a Markdown file, escaping all untrusted content to prevent
   Markdown/link injection.
6. **Optionally** publishes the body as a GitHub Release.

## Install

```bash
python -m pip install -r requirements.txt   # GitPython, rich(optional)
```

`GitPython 3.1+` and Python 3.9+ are the only hard requirements;
`rich` degrades to plain text if absent.

## Usage

```bash
# Generate since the most recent tag
python __main__.py generate --repo . --output CHANGELOG.md

# Explicit start revision
python __main__.py generate --repo ./proj --since v0.9.0

# Machine-readable summary
python __main__.py generate --repo . --output CHANGELOG.md --json

# Generate and publish a GitHub Release (needs GITHUB_TOKEN)
python __main__.py generate --repo . --output CHANGELOG.md \
    --publish --tag v1.2.0
```

### Options (`generate`)

| Flag | Effect |
|------|--------|
| `--repo PATH` | Git repository path (default `.`). |
| `--since REV` | Start revision/tag/branch (default: last tag). |
| `--output FILE` | Output Markdown path (default `CHANGELOG.md`). |
| `--title T` | Document title heading. |
| `--json` | Emit a machine-readable summary (commits, range, release URL). |
| `--publish` | Publish a GitHub Release with the generated body. |
| `--tag T` | Release tag (default: last resolved tag). |
| `--owner O` / `--repo-name R` | Override GitHub identity (else derived from the remote). |

Publishing requires the `GITHUB_TOKEN` environment variable and an
HTTPS/SSH `github.com` remote (owner/repo are derived automatically).

## Design

- `parser.py` — pure-function Conventional Commit parser
  (`CommitRecord`), breaking-change detection.
- `source.py` — GitPython wrapper + tag resolution (`RepoSnapshot`,
  `remote_owner_repo`); narrow interface keeps git out of parse/render.
- `render.py` — Markdown renderer with injection-safe escaping.
- `github.py` — optional GitHub Releases REST client (stdlib `urllib`),
  token from env, validated path components.
- `__main__.py` — argparse CLI with `--json` output.

All modules are Python 3.9+ compatible and follow SOLID separation.

## Security

See [`SECURITY.md`](SECURITY.md). Highlights: commit-message data is
escaped against Markdown/link injection (OWASP A03); no `eval`/shell;
git access via GitPython API only; the GitHub token is env-read-only and
never logged; owner/repo/tag validated before any API call.
