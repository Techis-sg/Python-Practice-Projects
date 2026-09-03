# Security

The report generator reads metrics from a database or CSV, builds
Excel/PDF reports, and emails them. Reports contain data that is
typically trusted (the analyst's own metrics), but the pipeline still
treats all inputs and outputs at trust boundaries. This document maps
each control to the OWASP Top 10 and notes where it is enforced and
verified.

## A03 — Injection

**SQL injection (database source).**

`datasource.DatabaseSource` issues queries through SQLAlchemy. Any
*filter values* would use parameterized binds; the only interpolated
piece is the table name, which is validated with
`_require_identifier` (must be a valid Python/SQL identifier). Verified:
`table="metrics; DROP TABLE x"` is rejected before any SQL is issued.
No user-provided string is ever concatenated into a query outside this
validated identifier.

**PDF/XML injection (report output).**

Report text (titles, categories, values) is placed into reportlab
paragraphs via `report._safe`, which escapes `&`, `<`, `>` (and is
applied to the title, category names, and row strings). This prevents a
hostile category or title from injecting paragraph markup or breaking
out of the PDF text stream. Verified: `<B>`, `&`, `> ` come out escaped.

**Command injection.**

No code is invoked from data; there is no `eval`/`exec`/`subprocess`
anywhere in the package.

## A02 — Cryptographic failures (secret handling)

- SMTP credentials (`SMTP_USER`, `SMTP_PASSWORD`) are read from
  environment variables only.
- They are never written to files, printed to stdout, or included in
  `--json` output.
- Mail is always sent over `STARTTLS` when the server advertises it
  (`mailer.send`).

## A07 — Identification & authentication failures

- Real email sending is **off by default** and gated behind explicit
  credentials: `send()` raises unless `SMTP_USER`/`SMTP_PASSWORD` are
  set. `--dry-run` performs validation without any network connection,
  so a misconfiguration cannot cause a surprise outbound connection.
- `--dry-run` prints exactly what would be sent (recipients, subject,
  host:port) for auditability, without sending.

## A09 — Data integrity / audit

- Empty sources are handled gracefully (a 0-row report is emitted)
  rather than a silent crash, so a scheduled job that finds no data still
  produces an observable artifact.
- The report is fully deterministic for a given dataset; totals are
  recomputed from the raw metrics each run, so summaries never hold
  stale cached values.

## A10 — Not applicable

No server-side request forgery surface exists beyond the user-requested
SMTP delivery (which requires explicit credentials and is dry-runnable).
Nothing here logs sensitive content.
