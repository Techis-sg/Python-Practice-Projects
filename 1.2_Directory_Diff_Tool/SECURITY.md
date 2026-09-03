# Security

This tool handles untrusted file paths and directory trees, so security is
treated as a hard boundary. Below is how it maps to the OWASP Top 10.

## OWASP Top 10 coverage

### A03 - Injection (including render/format injection)
File paths are untrusted input. They are **never** interpreted as rich
markup:

- The `rich` console is created with `markup=False`.
- Colour is applied only to static labels through `rich.text.Text` styles;
  paths are inserted as inert plain data.

This prevents a malicious filename such as `[red]...[/red]` (or worse, a
future markup-based escape) from altering terminal output.

### A01 - Broken Object Level Authorization / A05 - Security Misconfiguration (path traversal)
All filesystem operations are confined to the scanned/ target root:

- `index.py::index_tree` walks with symlinks **disabled** (`os.walk`
  default) and additionally filters symlinked directories from recursion
  via `Path.is_symlink()`.
- `index.py::_snapshot` skips any file that is a symlink (`os.path.islink`)
  or not a regular file, so a link pointing outside the root is never read.
- `sync.py::_resolve_within` re-validates every destination path so it
  cannot escape the target root, even if a crafted relative component
  (`..`) or absolute element is supplied.

### A07 - Identification & Authentication Failures / A09 - Logging (destructive operations)
- Deletion is **opt-in** (`--delete`). Without it, deletions are reported
  but never performed.
- `--dry-run` previews every action without modifying the filesystem.

## Reporting

If you find a security issue, open an issue or PR. Do not commit secrets,
credentials, or API keys to this repository.

## Threat model

Known limits (accepted):

- **TOCTOU:** a symlink swapped in between path validation and the actual
  write is not defended against. This tool is intended for use on trusted,
  single-process trees; do not run it against a live, attacker-writable
  tree.
- **Platform symlink testability:** a real symlink could not be exercised
  end-to-end in this environment (requires the Windows
  `SeCreateSymbolicLinkPrivilege`), but the guard logic is verifiably
  correct and standard.
