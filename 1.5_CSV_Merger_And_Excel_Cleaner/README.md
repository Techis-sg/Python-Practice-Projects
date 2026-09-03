# CSV/Excel Merger & Cleaner

Project 1.5 — merge multiple spreadsheet/CSV files that have **differing
schemas** into one clean, normalized dataset.

## What it does

1. **Reads** CSV, TSV, and Excel (`*.xlsx`, `*.xls`) files, detecting
   encoding (BOM/UTF-16/UTF-8) and CSV dialect automatically.
2. **Maps** each file's own column headers to a shared canonical schema,
   resolving common synonyms (e.g. `Cust Name` / `Name` / `Company` →
   `customer_name`; `Total` / `Revenue` → `amount`). Unmapped columns are
   reported as dropped, never silently merged.
3. **Cleans** each file: converts numeric/date columns to real types,
   replaces empty sentinels with missing values, fills missing cells, and
   removes duplicate rows.
4. **Merges** the normalized files into one output (outer-join on the
   union of columns), filling absent columns with `NaN`.
5. **Sanitizes** the output against spreadsheet formula injection before
   writing CSV or Excel.

## Install

```bash
python -m pip install -r requirements.txt   # pandas, openpyxl, rich, xlrd(optional)
```

`rich` is optional (plain-text fallback). `pandas` 2.x/3.x and
`openpyxl` 3.1 support Python 3.14.

## Usage

```bash
# Merge a directory of CSVs into one CSV
python __main__.py merge ./invoices/ --output merged.csv

# Merge specific files (mixed types) into Excel
python __main__.py merge a.csv b.xlsx c.tsv --output merged.xlsx

# Machine-readable per-file report + stats
python __main__.py merge ./invoices/ --output out.csv --json

# Custom column mapping: canonical <-> source
python __main__.py merge ./invoices/ --output out.csv --column-map map.json
```

`map.json` is `{ "canonical_column": "source_column_name" }`, e.g.
`{ "customer_name": "Buyer", "amount": "Total Due" }`.

### Options

| Flag | Effect |
|------|--------|
| `--output PATH` | Output path (`.csv` or `.xlsx`). **Required.** |
| `--column-map FILE` | Explicit `{canonical: source}` JSON override of synonyms. |
| `--no-dedup` | Keep duplicate rows. |
| `--fill VALUE` | Value substituted for missing cells (default empty). |
| `--strict-numeric` | Make non-numeric values in numeric columns `NaN`. |
| `--json` | Emit a per-file stats report (dropped columns, filled, coerced, deduped, formula cells neutralized). |

## Design

- `io_reader.py` — unified loading + **canonical schema boundary**
  (single place where differing headers are reconciled).
- `cleaner.py` — type coercion, missing-value handling, dedupe; returns
  `CleanStats`, never mutates input.
- `merger.py` — outer-join concatenation across differing schemas.
- `sanitize.py` — formula-injection neutralization for output.
- `__main__.py` — argparse CLI with `--json` machine output.

All modules are Python 3.9+ compatible and follow SOLID separation; each
concern owns one module with a single responsibility.

## Security

See [`SECURITY.md`](SECURITY.md). Highlights: output is neutralized
against Excel formula injection (OWASP A03); terminal/markup injection in
reports is disabled; cleaning is non-destructive and auditable; no cell
value is ever executed.
