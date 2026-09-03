# Security

The changelog generator processes untrusted git commit messages and can,
optionally, publish release notes to GitHub. This document maps each
control to the OWASP Top 10 and notes where it is enforced and how it was
verified.

## A03 — Injection

**Markdown injection in generated output.**

Commit descriptions, scopes, and author names are untrusted contributor
input. If written into Markdown unescaped, a hostile message could inject
document structure (headings, emphasis, code spans) or malicious links
(e.g. `[click](http://evil)`).

`render._md_inline` escapes every Markdown structural character
(`\`, `` ` ``, `*`, `_`, `#`, `[`, `]`, `<`, `>`, plus newlines) on all
user-derived text. Verified: `[click me](http://evil.com)`, `*bold*`,
`` `code` ``, and `## Big Heading` all render as inert escaped text, and
author names like `=[attacker]` are escaped too.

**Code execution via commit messages.**

Commit messages are parsed with the `re` module only — there is no
`eval`/`exec` anywhere. A commit message cannot trigger code execution.

**Command injection.**

All git access goes through the GitPython library's API
(`repo.iter_commits`, `repo.is_ancestor`). The tool never shells out to
`git` by interpolating user input into a shell command line, so commit
messages, tags, or revision strings cannot be turned into commands.

## A01 / A05 — Broken access control / misconfiguration

The optional GitHub publish path is the only network surface. Before any
request, `owner`, `repo`, and `tag` are validated against a strict
`[A-Za-z0-9._-]+` whitelist (`github._validate_component`), preventing
path-traversal or header/URL injection into the GitHub REST endpoint.
The request body is produced by `json.dumps` (correct JSON escaping) and
sent via `urllib` — never through a shell.

## A02 — Cryptographic failures (secret handling)

- The GitHub token is read exclusively from the `GITHUB_TOKEN`
  environment variable.
- It is sent only as a `Bearer` credential over HTTPS (`https://api.github.com`).
- It is **never** written to files, printed, or included in JSON/log
  output. The CLI's `--json` output intentionally omits any credentials.

## A07 — Identification & authentication failures

Publishing requires an explicit, authenticated token; there is no silent
or anonymous network call. Without a token (or without a resolvable
owner/repo), `--publish` fails with a clear error (exit 2) rather than
proceeding.

## A09 — Data integrity / audit

- Non-conventional commit messages are **not** silently discarded; they
  land in an explicit "Uncategorized" bucket so no history is lost.
- The generated file is written only after the whole pipeline produces
  a complete document; output is deterministic for a given range.
- The optional GitHub release is `draft: false`, making the published
  notes match what was generated (no silent edits).

## A10 — Not applicable

No server-side requests are made other than the explicitly requested
GitHub publish; nothing here logs credentials or sensitive content.
