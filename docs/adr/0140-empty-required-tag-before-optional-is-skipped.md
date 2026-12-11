# ADR 0140: An empty required tag before a resolving optional tag is treated as optional

- **Status**: Accepted
- **Date**: 2026-12-10
- **Extends**: 0138 (fallback chains, Unknown folders)
- **Supersedes in part**: 0138's in-place `Unknown` for every empty required folder tag, and 0010's MissingTag for a required tag in this one configuration

## Context

The natural way to write the common fallback in the editor is a solid
Album artist chip followed by an optional Artist chip. That rendered
`Unknown_Artist` when the album artist was missing: the solid chip
contributed its in-place `Unknown` (0138) and the optional chip then
printed its value after it. The owner expected the solid chip to behave
as optional in exactly that situation — skipped, with the optional
value standing alone.

## Decision

- **In any row, a required tag chip that resolves empty (no value, no
  fallback value, or nothing left after cleaning) is skipped — treated
  as if optional — when a later optional tag in the same row resolves.**
  The optional value then stands in its place, with the usual
  separator joining it to whatever precedes the skipped chip.
- When no later optional tag resolves, previous rules are untouched: a
  folder level contributes `Unknown` in place (0138), a file name or
  disc folder raises MissingTag and the file stays unplaced (0010).
- A required chip that resolves is never skipped; both values print,
  joined by the separator (0139), as before.

## Consequences

- `[Album artist][Artist optional]` now means exactly what
  `[Album artist optional][Artist optional]` means, at render time:
  album artist, else artist, else `Unknown` — the owner can leave the
  first chip solid as a statement of preference.
- The same applies in file names: an empty required Disc or Track chip
  followed by a resolving optional tag no longer blocks placement.
