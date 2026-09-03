# Security

The invoicing system stores financial data and emails untrusted customer
content wrapped inside a PDF. It also exposes a payment-gateway hook. This
document maps each control to the OWASP Top 10 and notes where it is
verified.

## A01 — Broken access control & data integrity

- Invoice and payment data lives in a JSON store that is only modified
  through a narrow API (`store.py`) that re-validates on load and write.
- Payment recording is **idempotency-keyed**: the same `reference` cannot
  be applied twice (verified: a duplicate reference is rejected with exit
  code 2), so double entry from a replayed webhook/retry is impossible.

## A02 — Cryptographic failures (secret handling)

- SMTP credentials (`SMTP_USER`/`SMTP_PASSWORD`) and the Stripe key
  (`STRIPE_API_KEY`) are read from the environment only, never passed
  inline, logged, or embedded.
- All money uses `Decimal`, never floating point, so rounding cannot
  silently alter billed/payment amounts (verified: totals and dues match
  by construction).

## A03 — Injection

**Header injection via customer name / subject / attachment name.**
`mailer._safe_header` strips CR/LF from every value placed into an email
header, so a hostile customer name or subject cannot add headers.

**PDF document injection.** Invoice text (customer name/address, line
descriptions, notes) is untrusted and rendered with reportlab's low-level
`canvas` text API — not `Paragraph` rich-text — and control characters are
stripped. Untrusted text therefore cannot inject rich-text directives or
graphics into the PDF (verified: extracted PDF text reflects literal data).

**Formula injection in recipient workflows.** If a customer later
re-imports the *CSV/Excel* side of a pipeline, numeric and text cells are
written as literals; the invoicing module itself only renders to PDF.

## A05 — Security misconfiguration

- The PDF is rendered with a fixed letter page and fixed fonts/colors; no
  external resource is fetched or embedded, so a hostile address cannot
  trigger a server-side request (A10 SSRF not applicable — nothing here
  fetches a URL derived from invoice data).

## A07 — Identification & authentication failures

- Email delivery is **dry-run by default** (`--dry-run`), which validates
  every argument without opening a connection, and real SMTP requires
  explicit environment credentials (verified: absent credentials fail fast
  with a clear message and exit code 2).
- The Stripe gateway fails fast when `STRIPE_API_KEY` is missing rather
  than degrading (verified: exit code 2), and requires the `stripe` SDK.

## A09 — Data integrity

- The JSON store is written **atomically** (temp file + `os.replace`), so
  a crash mid-write cannot corrupt or truncate billing history.
- On load, stored documents are re-validated (`invoice_from_dict`),
  rejecting malformed records rather than blindly trusting disk.

## A10 — Not applicable (SSRF/LLM not in scope)

The system performs no server-side requests derived from untrusted input:
Stripe checkout is only invoked with a validated invoice amount and a
fixed product name `Invoice {number}` after `{number}` is validated to a
single-line token.
