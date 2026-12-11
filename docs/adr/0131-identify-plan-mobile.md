# ADR 0131: The identify plan stacks on small screens

- **Status**: Accepted
- **Date**: 2026-12-10
- **Extends**: 0123 (mobile layout), 0128 (identify-by-fingerprint UI)

## Context

The identify dialog's review table (File / Match / Tags to write / Move
to) was built for desktop widths. On a phone (~390px) the four fixed
columns crushed the file path to a few characters per line and the tag
blob — including the multi-kilobyte `ACOUSTID_FINGERPRINT` value — ran
off the right edge, unreadable. This is the same failure class ADR 0123
fixed for the assign-tracks table.

## Decision

- **Each file is a stacked block at every width**: the relative path (full
  width, wrapping) with its match badge on the same row, then the tags as
  key/value rows (full key left, value right, one row per tag, values never
  wrapped — long values scroll sideways inside the box), then the move
  target (`→ <path>` or "Stays in place"). This supersedes the first cut,
  which stacked only below `sm` and kept a desktop table whose inline tag
  blob was just as unreadable.
- **The fingerprint value is hidden from the tag listing** at every
  width: it is still written on apply, but a 3KB base64 blob is neither
  reviewable nor informative in the plan view.

## Consequences

- The identify review — the one dialog a user must actually read before
  writing tags — is legible one-handed on a phone and scannable on
  desktop, including the drawer album that motivated the fingerprint path.
- One markup path serves both widths, so the presentation cannot drift;
  a long plan scrolls inside its capped box as before.
