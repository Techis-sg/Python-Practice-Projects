# Security

This tool reads potentially untrusted spreadsheet/CSV data and writes a
merged dataset. The controls below map to the OWASP Top 10 and are
applied at the boundaries where untrusted input can influence behavior.
Every control is enforced in code and exercised in verification.

## A03 — Injection

**Spreadsheet formula injection in output.**

When a cell value begins with a formula trigger character (`=`, `+`, `-`,
`@`), Excel/Sheets reinterprets it as a formula or command when a user
opens the generated file. A hostile source file can smuggle
`=HYPERLINK(...)`, `=cmd|...`, `@SUM`, etc. that would execute in the
viewer.

`sanitize.neutralize_formulas` (invoked automatically on every merge)
precedes any such string in a text column with a single quote `'` — the
standard Excel text-forcing escape. The original value is preserved as
visible text and never lost. The CLI reports the number of cells
neutralized in both `--json` and human output, so sanitization is
transparent.

Numeric cells are never modified (a leading `-` in a true numeric column
is a valid negative number); only string-bearing columns are scanned.

**Terminal markup injection.**

The report never renders untrusted cell values. The `rich` console is
constructed with `highlight=False` and `markup=False`, and output uses
`Text.assemble` with static label styles only, so hostile cell text
cannot be parsed as terminal markup.

## A01 / A05 — Untrusted data / misconfiguration

- No cell value is ever evaluated as code: there is no `eval`/`exec`,
  and pandas is used purely for parsing and transformation.
- Only user-supplied CLI paths are opened, and only for reading. Input
  directories are walked with `Path.rglob`, never resolving symlink
  targets that could point outside the requested tree.
- Unsupported or missing inputs fail with a clear error (exit 2) rather
  than proceeding on partial or fabricated data.

## A09 — Data integrity / logging failures

- Cleaning is **non-destructive**: every transform works on a `deepcopy`,
  so a failed operation cannot corrupt an in-memory dataset mid-pipeline.
- Statistics (rows, filled, coerced, deduped, neutralized, dropped
  columns) are produced per source file so a user can audit what changed.
- Missing values are explicitly filled (default empty/`NaN`), never
  silently fabricated. Duplicate removal is reported explicitly.

## A02 / A07 / A10 — Not applicable

- No cryptographic operations, secrets, or credentials are handled.
- No authentication surfaces; the tool operates only on locally provided
  files.
- Server-side request forgery and logging of sensitive data do not apply
  to this offline CLI.

## Scope notes

- CSV dialect (separator) and encoding (BOM/UTF-8/UTF-16) are detected,
  but this is a heuristic; treat unusual encodings with care.
- `.xls` (legacy binary) support depends on `xlrd`; it is not installed
  by default. Use `.xlsx` (openpyxl) for full fidelity.
