# Security

The aggregator pulls untrusted third-party feed content (titles,
summaries, links), deduplicates it, categorizes it, and places it inside
an email body. This document maps each control to the OWASP Top 10 and
notes where it is enforced and verified.

## A03 — Injection

**Cross-site scripting through the HTML digest.**

Feed titles/summaries can contain hostile HTML (e.g.
`<script>alert(1)</script>`, `<img src=x onerror=...>`). The HTML email
body must never carry executable markup into a user's mail client.

Two independent layers protect the output:
1. `fetch._plain` removes all HTML tags and unescapes entities when
   flattening an entry, so only plain text ever enters the pipeline.
2. `digest._esc` HTML-escapes every fragment (title, summary) and every
   `href` value before it is placed into the HTML body.

**Verified:** a feed item whose title contained `<script>alert(1)</script>
& <b>bold</b>` and whose summary contained `<img src=x onerror=alert(1)>`
renders with the script removed entirely, the `&` escaped to `&amp;`, and
the `href` value `http://evil.com/?a=1&b=2` correctly escaped to
`&amp;` — no executable HTML survives.

**No evaluation of feed content.** Feed data is only parsed (feedparser),
never `eval`ed, never treated as a template, and never fetched/opened as
a URL by the tool. Links are emitted as inert data.

**Plain-text part** contains no markup by construction.

## A09 — Data integrity

- The "seen" state (`SeenStore`) is persisted as a JSON file written
  atomically (temp file + `replace`), so a crash mid-write cannot
  corrupt the set and cause duplicate or lost items.
- Cross-feed duplicates are removed within a single run by normalized
  link (else normalized title hash), verified: an item present in two
  feeds appears once in the digest.

## A02 — Cryptographic failures (secret handling)

- SMTP credentials (`SMTP_USER`/`SMTP_PASSWORD`) come from the
  environment only and are never written, printed, or logged.
- Mail is sent over STARTTLS when the server advertises it.

## A07 — Identification & authentication failures

- Real email delivery is off by default and requires explicit
  credentials; `--dry-run` prints exactly what would be sent without any
  network connection.

## A10 — Not applicable

No server-side request forgery: the tool only fetches the specific feeds
a user configured (or loads local files), and the optional SMTP delivery
is explicit and dry-runnable. Nothing here logs credentials or sensitive
content.
