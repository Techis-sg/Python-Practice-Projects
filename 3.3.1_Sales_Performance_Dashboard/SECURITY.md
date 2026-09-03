# Security

The dashboard loads sales data from an external database or user-supplied
CSV, and emits HTML/CSV/JSON. Category, product, region, and source values
are untrusted input. This document maps each control to the OWASP Top 10
and notes where it is verified.

## A02 — Cryptographic failures (secret handling)

- Database access uses an environment variable (`SALES_DB_URL`) only;
  credentials are never passed inline, logged, or embedded.
- Money metrics use integer/revenue computations from raw numeric units;
  the CSV/JSON exports emit exact values — no floating-point drift in
  grouping/sums beyond pandas' standard numeric handling.

## A03 — Injection

**CSV formula injection.** Categorical values that begin with `=`, `+`,
`-`, or `@` (e.g. a hostile `=HYPERLINK("http://evil")` category) are
written to the exported CSV as quoted literal cells, never as executable
formulas, so they cannot execute macros in a downstream spreadsheet
(verified: the hostile category is quoted as a literal in `--csv-out`).

**HTML injection.** Chart titles and labels are serialized by Plotly,
which HTML-escapes text by default, and the report page injects only
numeric KPIs computed from the data. A hostile category/product value
cannot escape into executable markup.

## A05 — Security misconfiguration

- The PostgreSQL source is optional and only contacted when
  `SALES_DB_URL` is explicitly set; without it the tool falls back to a
  deterministic local sample and performs no network I/O (no surprise
  outbound connections).
- The Streamlit app runs with default safe settings; no custom HTML
  rendering path exists that would bypass escaping.

## A09 / A10 — Data integrity & SSRF

- No server-side request is ever derived from a category, product, region,
  or CSV header value; the database URL is read from env, never from
  untrusted data (SSRF not applicable — verified via the hostile-CSV test
  above, which triggers no network activity).
- Reports are written deterministically; invalid or missing explicit
  inputs (e.g. a missing `--csv`) fail fast with a clear message.
