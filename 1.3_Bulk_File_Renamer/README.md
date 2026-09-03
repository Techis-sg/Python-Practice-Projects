# Bulk File Renamer / Organizer

Organizes files into folders by rules derived from their metadata
(EXIF capture date for photos, otherwise modified time, plus extension /
parent-dir) and supports safe, pattern-based bulk renaming — all with
`--dry-run` previews and never silently overwriting data.

## Business value

- Saves operations/admin hours that would otherwise be spent manually
  sorting hundreds of files (photos by year/month, documents by type,
  etc.).
- Renames files in bulk with predictable numbering and collision
  protection, replacing error-prone manual rename marathons.

## What it does

1. **Metadata extraction:** reads each file's size, mtime, extension, and
   (for images) the EXIF capture date via Pillow. Falls back to mtime
   when EXIF is absent or Pillow is unavailable.
2. **Rule engine:** declarative JSON rules map a file to a destination
   folder (e.g. `photos/{year}/{month}`, `docs`). No code is executed
   from rules.
3. **Organize:** moves files into rule-derived subfolders — with dry-run,
   collision-safe naming, and rollback on mid-batch failure.
4. **Bulk rename:** renames files within one directory using a pattern
   like `IMG_{n:04d}` (zero-padded sequential numbering), with an
   optional extension filter and `--overwrite` gate.

## Security

Paths and filenames are untrusted and rendered as inert data (markup is
disabled); destination paths are validated against traversal; destructive
operations require explicit flags and roll back on failure. See
[SECURITY.md](SECURITY.md) for the full OWASP mapping.

## Tech stack

- Python 3.9+ (type hints, dataclasses, stdlib `os`/`shutil`/`pathlib`)
- `Pillow` (official imaging library) — optional EXIF capture-date
- `rich` (optional) — formatted CLI output; plain-text fallback

## Setup

```bash
cd 1.3_Bulk_File_Renamer
pip install -r requirements.txt
```

Pillow and rich are optional at runtime (graceful degradation to mtime
and plain text).

## Usage

### Organize (move files by rules)

Rules file `rules.json`:

```json
{
  "default": "misc",
  "rules": {
    "photos": { "matcher": "ext", "extensions": ["jpg", "jpeg", "png"],
                "template": "photos/{year}/{month}" },
    "text":   { "matcher": "ext", "extensions": ["txt", "md"],
                "template": "docs" }
  }
}
```

```bash
# Preview what would move
python __main__.py organize --source <dir> --target <out> \
    --rules rules.json --dry-run

# Actually move them
python __main__.py organize --source <dir> --target <out> \
    --rules rules.json

# Cap files per destination folder
python __main__.py organize --source <dir> --target <out> \
    --rules rules.json --max-children 100

# Machine-readable output
python __main__.py organize --source <dir> --target <out> \
    --rules rules.json --dry-run --json
```

**Rule matchers:**

| matcher | spec                          | matches when                          |
|---------|-------------------------------|---------------------------------------|
| `ext`   | `{"extensions": ["jpg","png"]}` | file extension is in the list       |
| `before`| `{"date": "2020-01-01"}`      | file capture/mtime is before the date |

**Template tokens:** `{year}`, `{month}`, `{ext}`, `{dirname}`. Unknown
tokens or `..`/`~` segments are rejected.

### Rename (bulk, within one directory)

```bash
# Preview
python __main__.py rename --dir <dir> --pattern 'IMG_{n:04d}' --ext jpg png --dry-run

# Apply (jpg + png only)
python __main__.py rename --dir <dir> --pattern 'IMG_{n:04d}' --ext jpg png

# Allow overwriting an existing target name
python __main__.py rename --dir <dir> --pattern 'IMG_{n:04d}' --overwrite
```

`{n}` is the 1-based index; `{n:04d}` zero-pads to 4 digits. The original
extension is preserved when the pattern has none.

## Safety guarantees

- **Non-destructive default:** use `--dry-run` to preview; without it,
  `rename` never clobbers (unless `--overwrite`) and `organize` never
  overwrites (collision suffix).
- **Rollback:** a mid-batch failure moves previously applied files back.
- **Path-traversal safe:** destinations are confined to their roots;
  symlinks are not followed.
- **No code from rules:** matchers are constrained classes, not `eval`.

## Exit codes

- `0` — success.
- `2` — invalid arguments, rules, or a filesystem/security error (written
  to stderr).

## Project layout

```
1.3_Bulk_File_Renamer/
├── __init__.py     # package metadata
├── __main__.py     # argparse CLI (organize / rename, --dry-run, --json)
├── models.py       # FileMeta shared type
├── meta.py         # metadata extraction (EXIF via Pillow, mtime fallback)
├── rules.py        # declarative rule engine + safe template rendering
├── organizer.py    # rule-driven move with collisions + rollback
├── rename.py       # bulk rename with collision/clobber/traversal safety
└── SECURITY.md / README.md
```

## Assumptions

- Only immediate (non-recursive) files are rearranged/renamed.
- Hidden files (leading `.` or `~`) and symlinks are ignored.
- EXIF capture timestamps are treated as UTC for stable ordering; this is
  a documented simplification for a wall-clock capture time.
