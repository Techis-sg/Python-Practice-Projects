# Duplicate File Finder

Scans a directory tree, identifies files with identical content by
SHA-256 hash, reports the duplicates, and supports safe removal to
reclaim duplicated storage.

## Business value

- Reclaims wasted storage across shared drives / backup folders by
  surfacing and removing redundant copies.
- Detects duplicates by **content**, not filename or timestamp, so it
  catches renamed or retimed copies that naive tools miss.

## What it does

1. **Scan:** walks the tree (no symlink following), buckets files by size,
   then hashes same-size files in bounded chunks (SHA-256). Size-unique
   files are never hashed, keeping large scans fast.
2. **Report:** groups content-identical files into duplicate clusters and
   shows how much storage is reclaimable.
3. **Remove (opt-in):** deletes all-but-one copy per cluster, with
   `--keep` to preserve specific paths, `--dry-run` to preview, and a
   mandatory `--yes` confirmation for real deletion.

## Security

Paths are rendered as inert data; every deletion target is validated to
stay within the scanned root; deletion requires explicit `--yes` and
never removes a `--keep`-listed file. See [SECURITY.md](SECURITY.md).

## Tech stack

- Python 3.9+ (type hints, dataclasses, stdlib `hashlib`/`os`/`pathlib`)
- `rich` (optional) — formatted CLI output; plain-text fallback
- No other runtime dependencies

## Setup

```bash
cd 1.4_Duplicate_File_Finder
pip install -r requirements.txt
```

`rich` is optional; the tool degrades to plain text if absent.

## Usage

```bash
# Report duplicate groups (human-readable)
python __main__.py scan <dir>

# Machine-readable report
python __main__.py scan <dir> --json

# Preview which files would be removed
python __main__.py scan <dir> --delete --dry-run

# Actually remove all-but-one copy per cluster (confirmation required)
python __main__.py scan <dir> --delete --yes

# Remove but force-preserve specific paths
python __main__.py scan <dir> --delete --yes --keep backups/a.txt --keep docs/x.txt

# Bump the minimum size and include hidden files
python __main__.py scan <dir> --min-size 1024 --include-hidden
```

### Example report (JSON)

```json
{
  "reclaimable_bytes": 44,
  "clusters": [
    {
      "digest": "d03ccd8f...",
      "size": 16,
      "paths": ["a.txt", "sub/b.txt", "sub/deep/c.txt"],
      "reclaimable": 32
    }
  ]
}
```

## Behaviour & safety guarantees

- **Never deletes implicitly:** real deletion requires `--delete --yes`.
- **Always retains one copy** per duplicate cluster by default.
- **`--keep` paths are never deleted.**
- **Safe extensions ignored by default:** `.iso`, `.img`, `.vhdx`,
  `.log`, `.tmp`, `.cache`, `.pyc`, `.o`, `.so`, `.dll`, `.exe` — use
  `--include-hidden` only to scan hidden files; there is no flag to
  re-enable excluded extensions (they're intentionally omitted to avoid
  hashing huge or unstable binaries). *(If you need finer control, the
  scan engine accepts a custom exclude set via its API.)*
- **Path-traversal safe:** deletion targets cannot escape the scanned
  root; symlinks are never followed.

## Exit codes

- `0` — success.
- `2` — invalid arguments, unreachable/unsafe path, or a deletion that
  requires confirmation.

## Project layout

```
1.4_Duplicate_File_Finder/
├── __init__.py     # package metadata
├── __main__.py     # argparse CLI (scan, --delete/--yes/--dry-run/--keep, --json)
├── scan.py         # secure walk + size-bucketed chunked SHA-256
├── finder.py       # duplicate clustering + reclaim analysis
├── cleanup.py      # safe, root-confined, opt-in deletion
└── SECURITY.md / README.md
```

## Assumptions

- Duplicates are defined by identical byte content (same size + SHA-256).
- Hidden files (leading `.` or `~`) and symlinks are skipped by default.
- Large/unstable binary and log extensions are excluded by default.
- Deletion preserves one copy per cluster unless `--keep` is used.
