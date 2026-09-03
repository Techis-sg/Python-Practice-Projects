# Security

This tool scans untrusted directory trees and can delete files, so
filesystem safety and output rendering are treated as hard boundaries.
OWASP Top 10 mapping:

## A03 - Injection (render/format injection)
File paths and names are untrusted input and are **never** rendered as
rich markup:

- The `rich` console runs with `markup=False`.
- Colour is applied only to trusted labels via `rich.text.Text` styles;
  paths are inserted as inert plain data.

A hostile filename such as `[bold red]dupe1[white]note.txt` is verified
to render literally (no colour/format injection for the path).

## A01/A05 - Path traversal & security misconfiguration
- `scan_tree` never follows symlinks and does not descend into symlinked
  directories; paths returned are relative to the scanned root only.
- `cleanup._resolve_within` validates every deletion target to remain
  within the scanned root (verified against `../../etc/passwd`,
  `a/../../x`, and `..\escape`).

## A09 - Logging / Data integrity (data-loss prevention)
Deletion is deliberately conservative:

- Actual deletion always requires both `--delete` and `--yes`; without
  them the tool refuses (exit 2) or dry-runs.
- `--keep <relpath>` guarantees that path is never deleted (verified).
- By default one copy per duplicate cluster is always retained.
- Hidden files, symlinks, and large/unstable extensions (`.iso`, `.log`,
  `.tmp`, ...) are excluded from scanning, so they are never candidates
  for removal.

## Reporting

Report security issues via an issue or PR. Never commit secrets or
credentials.

## Threat model

Accepted limits:

- **TOCTOU:** a file could be changed between hashing and deletion. Since
  deletion is opt-in and requires explicit confirmation, a human reviews
  the plan first. Do not run `--delete --yes` against a live,
  attacker-writable tree without inspecting the dry-run output.
- Zero-length duplicate detection: files of size 0 are detected as
  duplicates by hash; deletion still follows the same conservative rules.
