# ADR 0134: Optional chip groups in the layout template

- **Status**: Accepted (the folder-level skip rule is superseded by [0135](0135-tap-cycle-and-invalid-optional-folder-levels.md); the all-tags-required group rule by [0138](0138-optional-fallback-chains-and-unknown-folders.md))
- **Date**: 2026-12-10
- **Extends**: 0037 (layout template), 0010 (empty tags), 0132 (layout editor)

## Context

Other music organizers mark a block with braces —
`%albumartist/%album{/%disc}/{%track - }%title.%extension` — and drop the
whole block when any tag inside it is empty, literal text included.
Tagwright's chips had no such thing: an empty tag makes the file unplaced
(0010), so a year prefix or a disc segment either always prints or blocks
placement. Other good ideas in that scheme: an artist initial (ignoring a
leading "The"), an original-year placeholder (Tagwright already has
Original year), and sort names.

## Decision

- **A chip may be `optional`. Consecutive optional chips form a group** —
  the chip editor's translation of the `{...}` block. A group
  prints only when every tag chip in it resolves to a value (after its
  fallback, if any); otherwise the whole group, literals included, prints
  nothing. A group with no tag chip always prints, and validation warns
  about it. A required chip next to a group keeps today's rule: empty
  means the file stays unplaced (0010).
- **A folder level whose tags are all optional and which renders empty is
  skipped**, like those organizers skip empty directories. A level with a
  required tag that renders empty still refuses placement. An emptied
  file name still refuses.
- **Two palette additions** from the research: **Sort album artist**
  (the real `ALBUMARTISTSORT` tag) and **Artist initial**, computed from
  `ALBUMARTIST` alone (leading "The" ignored, first letter uppercased;
  empty when the tag is missing) — no `ARTIST` fallback, per 0010.
- **Not adopted**: length/bitrate-style placeholders (a path should not
  encode codec statistics), the compilation album-artist rewrite some
  organizers do (Tagwright requires the tag as its source, 0010), and
  multi-tag fallback chains (the single per-chip fallback covers the
  `$if2` case).

## Consequences

- `{year-}` prefixes, optional disc segments in folder levels, and
  optional filename parts are one checkbox per chip in the editor,
  previewed live like everything else in the template.
- The default template is unchanged and renders exactly as before;
  `optional` appears in stored templates only when set.
