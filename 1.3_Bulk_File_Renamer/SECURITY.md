# Security

This tool moves and renames untrusted files, so filesystem and rendering
safety are hard boundaries. Below is the OWASP Top 10 mapping.

## OWASP Top 10 coverage

### A03 - Injection (render/format injection)
File names and paths are untrusted input and are **never** rendered as
rich markup:

- The `rich` console runs with `markup=False`.
- Colour is applied only to trusted labels via `rich.text.Text` styles;
  paths are inserted as inert plain data.

A hostile filename such as `[bold red]evil[green]note.txt` is verified to
render literally (no colour injection for the path).

### A03 - Injection (no code execution)
Rule configuration is declarative JSON. Rule logic is implemented as
constrained matcher classes; untrusted rule specs are **never** passed to
`eval()` / `exec()` / dynamic code. Unknown matchers and tokens are
rejected.

### A01/A05 - Path traversal
Every destination path is validated to stay within its root:

- `rename.py::_resolve_within` blocks targets that resolve outside the
  target directory (verified against `../`, `sub/`, and `a/../b`).
- `organizer.py::_resolve_within` does the same for rule-derived folders.
- `rules.py` rejects traversing templates (`..`, `~`) at config-load time
  and again at render time.
- Symlinks are not followed when scanning (`_iter_files`).

### A09 - Security Logging / Data Integrity (data-loss prevention)
Neither command silently destroys data:

- Both `organize` and `rename` are non-destructive by default; use
  `--dry-run` to preview.
- Collisions are resolved by appending a numbered suffix (organize) or
  rejected unless `--overwrite` (rename) — never silently overwritten.
- Mid-batch failures roll back already-applied moves/renames so a failed
  run never leaves the tree half-modified.

## Reporting

Report security issues via an issue or PR. Never commit secrets or
credentials.

## Threat model

Known, accepted limits:

- **TOCTOU:** a file/symlink could be swapped between the final path
  validation and the actual move/rename. This tool targets trusted,
  single-process trees; do not point it at a live, attacker-writable
  directory.
- Rollback is best-effort: if a rollback move itself fails, the error is
  reported but not retried.
