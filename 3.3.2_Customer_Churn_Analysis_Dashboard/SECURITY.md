# Security

The churn dashboard loads customer records from an external database or
user-supplied CSV and turns them into churn predictions, HTML/CSV/JSON
output, and an interactive dashboard. Customer attribute values are
untrusted input. This document maps each control to the OWASP Top 10 and
notes where it is verified.

## A02 — Cryptographic failures (secret handling)

- Database access uses an environment variable (`CUSTOMERS_DB_URL`) only;
  credentials are never passed inline, logged, or embedded. Without the
  env var the tool falls back to a local sample and performs no network
  I/O.

## A03 — Injection

**Feature/model injection.** Categorical attributes (contract type,
payment method) are mapped through **fixed, allowlisted vocabularies**
(`features.CONTRACT_ORDER`, etc.); a hostile value that is not in the
vocabulary becomes an "unknown" bucket rather than being interpreted as
code or a dynamic key. No string from the data is ever evaluated or used
to select a column/function (verified: dataset loads route through the
same normalize path regardless of value content).

**CSV formula injection.** Numeric/text cells (e.g. customer ids, reason
text) are written to exported CSV as literal cells via :mod:`csv`, so a
value that begins with `=`, `+`, `-`, or `@` cannot become an executable
spreadsheet formula.

**HTML injection.** Report markup and chart labels are escaped (Plotly
escapes text by default); only numbers are interpolated into the page
summary, so hostile attribute text cannot inject markup.

## A05 — Security misconfiguration

- The PostgreSQL source is optional and only contacted when
  `CUSTOMERS_DB_URL` is explicitly set; otherwise no outbound connection
  is made from untrusted data.
- The `SklearnModel` is explicitly opt-in via ``--scorer sklearn``; the
  default path (`RuleScorer`) needs no model artifact and performs no
  code execution from data.

## A09 / A10 — Data integrity & SSRF

- No server-side request is ever derived from customer data; the database
  URL comes from the environment, never from untrusted input (SSRF not
  applicable).
- Invalid or missing explicit inputs (e.g. a missing `--csv`) fail fast
  with a clear message rather than silently degrading.

## Model notes

- The `RuleScorer` surfaces a human-readable `reason`, so an at-risk
  verdict can be audited; the synthetic sample is deterministic (seeded)
  for reproducible demonstrations.
