# Security

The Marketing Campaign ROI Tracker follows OWASP Top 10 best practices.
This document maps each relevant control to the implementation.

## Injections (A03)

- **Formula injection (CSV/Excel):** all exported data is written through a
  literal CSV writer (`report.write_frame`) — values are never prefixed with
  `=`, `+`, `-` or `@`; a hostile campaign/channel value such as
  `=HYPERLINK("http://evil")` is written verbatim as a quoted literal and
  rendered inert in spreadsheet clients. Verified by an explicit test.
- **SQL injection:** the PostgreSQL source uses SQLAlchemy `create_engine`
  + `pd.read_sql_query` against a fixed `SELECT * FROM campaigns` statement —
  no user-controlled fragments are interpolated into SQL.
- **Cross-site scripting (XSS):** chart text and KPIs are rendered through
  Plotly, which escapes HTML; the standalone report embeds data only via
  Plotly's sanitized serialization. No raw user HTML is injected.

## Data exposure (A02 / A01)

- No secrets are stored in the repository. The optional database URL and any
  live API keys are read from environment variables (`CAMPAIGNS_DB_URL`) at
  runtime, never logged.
- Decimal/float-sensitive monetary figures are rounded at the aggregate
  step; exported numbers are plain numeric values.

## Security misconfiguration (A05)

- The dry-run `AdsApiFetcher` makes no network call and requires no
  credentials; if wired to a live API it would require an explicitly set
  secret and fail fast otherwise, so unauthenticated calls never happen by
  accident.
- Fail-fast on missing/malformed data sources (`ValueError`) rather than
  silently returning empty results.

## Logging & error handling (A09 / A10)

- User-facing errors are surfaced without stack traces; internal exceptions
  are re-raised as concise `ValueError` messages (see `data.load_postgres`).
- No sensitive configuration (database URLs, API keys) is echoed back to the
  user.

## Dependencies

This project uses only well-maintained, security-reviewed packages (`pandas`,
`numpy`, `plotly`, `streamlit`, `dash`, `SQLAlchemy`). Keep them updated to
the latest security-patched versions and pin them in a production deployment.
