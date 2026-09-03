# Security

The scheduler stores scheduled content and publishes it to third-party
platforms, reading external analytics. Post text, media paths, and
platform labels are untrusted input. This document maps each control to
the OWASP Top 10 and notes where it is verified.

## A01 — Broken access control & data integrity

- The schedule lives in a JSON store only modified through a narrow API
  (`scheduler.py`) that re-validates every post on load.
- A post is removed from the queue **only after** the publisher reports a
  successful publish (and only when not in dry-run), so a failed/retried
  publish cannot double-post.
- Platform and publisher selection never derive permissions or scope from
  untrusted input; they are fixed allowlists / explicit CLI flags.

## A02 — Cryptographic failures (secret handling)

- `SOCIAL_API_TOKEN` is read from the environment only, never inline,
  logged, or embedded.
- Analytics figures use `Decimal`, never floating point, so reported
  engagement rates and CTRs cannot drift or be silently altered by round
  trips (verified: 24.00% / 22.50% etc. match by construction).

## A03 — Injection

**Platform/path injection.** Posting to an API or resolving a media path
is gated by an allowlisted platform slug (`content.PLATFORMS`); a hostile
platform value is rejected before any URL/path/API target is built
(verified: `myspace` is refused with exit code 2).

**Payload injection.** Post text is normalized to a single line
(`content._one_line`), collapsing CR/LF and whitespace, so a hostile post
cannot inject extra API fields, headers, or JSON structure.

## A05 / A10 — Misconfiguration & SSRF

- The `http` publisher never constructs a vendor URL from untrusted input;
  the target/callable is injected at build time (verified: no token runs a
  clean fail), so a post cannot trigger a request to an attacker-chosen
  host.

## A07 — Identification & authentication failures

- Publishing defaults to **dry-run** (`--dry-run`), which validates the
  queue without side effects.
- The `http` publisher requires an explicit `SOCIAL_API_TOKEN`; absent
  credentials fail fast with a clear message rather than degrading
  silently (verified).

## A09 — Data integrity

- The queue and the outbox are written **atomically** (temp file +
  `os.replace`), so a crash mid-write cannot corrupt the schedule or the
  analytics log.
- On load, stored posts are re-validated (`validate_post`), rejecting
  malformed records rather than blindly trusting disk.
