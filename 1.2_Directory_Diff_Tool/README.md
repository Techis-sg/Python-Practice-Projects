# Directory Diff/Sync Tool

Compares two directory trees by **content** (SHA-256) and reports or
reconciles differences: new, modified, and deleted files. Reconciles a
source (authoritative) tree against a target tree.

## Business value

- Replaces manual reconciliation of backup folders or environments (e.g.
  dev vs. prod file drift) with a one-command, reproducible check.
- Sync is **content-based**, so identical files are never copied again
  regardless of timestamps, saving bandwidth and disk on repeated runs.

## What it does

1. **Index**: walks both trees, hashing every regular file (SHA-256,
   bounded 1 MiB reads). Hidden files/dirs and symlinks are skipped.
2. **Diff**: classifies each path as `added`, `modified`, `deleted`, or
   `identical`, by size fast-path then content digest — never by mtime.
3. **Sync** (optional): copies new/modified files to the target and (only
   if `--delete` is passed) removes files missing from the source.
   Supports `--dry-run` for preview, and a non-destructive default.

## Tech stack

- Python 3.9+ (type hints, dataclasses, stdlib `os`/`hashlib`/`shutil`)
- `rich` (optional) — formatted CLI output; plain-text fallback if absent
- Security-hardened per OWASP Top 10 (see [SECURITY.md](SECURITY.md))

## Setup

```bash
cd 1.2_Directory_Diff_Tool
pip install -r requirements.txt
```

`rich` is optional; the tool degrades to plain text if not installed.

## Usage

```bash
# Report differences (add/modify/delete) as formatted or JSON output
python __main__.py diff --source <dir> --target <dir>
python __main__.py diff --source <dir> --target <dir> --json

# Preview what a sync would do (no files changed)
python __main__.py sync --source <dir> --target <dir> --dry-run

# Actually apply copies + deletions (deletions need --delete)
python __main__.py sync --source <dir> --target <dir> --delete
```

### Example diff output

```
Source -> Target diff
+ added     (1)
  newfile.log
~ modified  (2)
  sub/b.txt  [inject]evil.txt
- deleted   (1)
  orphan.tmp
= identical (1 files)
```

`--json` emits the same data machine-readably (safe for scripts):

```json
{
  "added": ["newfile.log"],
  "modified": ["sub/b.txt", "[inject]evil.txt"],
  "deleted": ["orphan.tmp"],
  "common_count": 1
}
```

## Behaviour & safety guarantees

- **Non-destructive by default.** A sync without `--delete` only copies;
  deletions are reported but never executed.
- **Dry-run** shows exactly what would happen without touching anything.
- **Path-traversal safe.** Paths are validated to stay inside their roots;
  symlinks are never followed.
- **Hidden files** (leading `.` or `~`) are ignored to keep syncs
  predictable.

## Exit codes

- `0` — success (diff, or sync completed).
- `2` — invalid arguments or a filesystem/security error (written to
  stderr).

## Project layout

```
1.2_Directory_Diff_Tool/
├── __init__.py     # package metadata
├── __main__.py     # argparse CLI (diff/sync, --dry-run, --delete, --json)
├── index.py        # secure tree traversal + SHA-256 content indexing
├── diff.py         # content-based difference classification
└── sync.py         # safe reconcile (copy/delete) with root confinement
```

## Assumptions

- Files are compared by content only; identical content is always "equal".
- Symlinks, sockets, and other non-regular files are intentionally ignored.
- The tool is designed for trusted, single-process trees (see the TOCTOU
  note in [SECURITY.md](SECURITY.md)).
