# Security

The meeting bot takes untrusted participant calendar data and user
subject/description text and turns it into an email + calendar (ICS)
invitation. This document maps each control to the OWASP Top 10.

## A03 — Injection

**iCalendar (ICS) injection through participant/subject text.**

A malicious subject, description, or location could otherwise inject
`\r\nATTENDEE:...`, `END:VEVENT`, or other ICS structure to add
attendees or corrupt the event. Mitigations, all verified:

1. `invite._clean` strips CR/LF (replaced with a space) from every
   user-derived text field before it is emitted onto an ICS line, then
   escapes backslashes, semicolons, and commas for RFC 5545 text.
2. The `UID` and `DTSTAMP` are generated internally, never from user
   input.
3. Attendees are emitted only from the validated participant list, never
   derived from free-form text.

**Verified:** a subject of
`Hi\r\nATTENDEE:mailto:hacked@x.com\r\nEND:VEVENT` renders as a single,
flattened `SUMMARY:Hi ATTENDEE:mailto:hacked@x.com END:VEVENT` line —
no new attendee, no early `END:VEVENT`, so no ICS structure is injected.

**Email headers.** The subject is set via `EmailMessage`/`MIME` headers,
which rejects embedded CR/LF in header values, so a hostile subject
cannot add headers (no header injection).

**Email body.** The plain-text body is built from the same sanitized
fields and delivered as a separate `text/plain` part, so no markup is
interpreted.

## A02 — Cryptographic failures (secret handling)

- SMTP login (`SMTP_USER`/`SMTP_PASSWORD`) is read from the environment
  only and never printed or logged.
- Delivery uses STARTTLS when the server supports it.
- Real sends fail fast with a clear message if credentials are absent
  (verified: exit code 2), rather than falling back to insecure
  plaintext with empty credentials.

## A07 — Identification & authentication failures

- `--dry-run` validates every argument and prints exactly what would be
  sent without opening a network connection, so failures surface before
  a real send.
- The Google backend requires explicit service-account credentials and
  fails clearly when its optional dependency is absent, rather than
  degrading silently.

## A10 — Not applicable

No server-side request forgery: the tool reads a local schedule file (or
a configured Google Calendar) and sends only to explicitly listed
participants. No free-form URL from feed/input is fetched.
