# ADR 0137: No tag twice in the same box; a small picked-up hint returns

- **Status**: Accepted
- **Date**: 2026-12-10
- **Extends**: 0132 (tap-to-place editor), 0136 (palette tap cycle), 0037 (layout template)

## Context

Testing the editor on a phone put two "Album artist" chips side by side in
Folder level 1: the palette could be placed again and again, and nothing
said so. Duplicates are not always wrong — the bliss default itself uses
Disc in both the disc folder and the file name — but the same tag twice in
one box (row) only ever repeats a value.

Removing the hint bar in [0136](0136-palette-tap-cycle.md) also went a
step too far: with the palette scrolled off-screen, the picked-up state
was easy to miss.

## Decision

- **A tag may appear at most once per box** (folder level, disc folder,
  file name). Reuse in a different box stays allowed — Disc in the disc
  folder and in the file name is the standing example. The rule is
  enforced twice: the editor refuses the placement with a toast (tap-place
  and drag alike, moving a chip included), and template validation reports
  it as an error, so a stored template can never hold the duplicate.
- **A small one-line hint returns** while a palette tag is picked up: the
  tag's name and whether it is armed plain or as optional ("selected —
  tap a row to place it, tap it again for optional"). No button, no bar —
  the third tap still puts it back (0136).

## Consequences

- The phone flow that produced the screenshot now answers with
  "Album artist is already in this row" and places nothing.
- The bliss default and any cross-box reuse validate exactly as before.
