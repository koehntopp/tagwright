# ADR 0123: The board and inspector work at phone widths

- **Status**: Accepted
- **Date**: 2026-12-09
- **Extends**: 0030 (layout), 0085/0087 (list view), 0115 (compact search below 1800 px)

## Context

The layout was built for a wide monitor: a shrink-0 600/720 px job-status
segment in the header, the board and a 600/720 px inspector side by side,
four cover fields in a row, six pipeline steps in a grid. At a phone width
(~390 px) the fixed segments forced horizontal overflow — the inspector
started off-screen to the right and its actions (Run fixes, Move) were
clipped; dialogs could also exceed the viewport height.

## Decision

- **Below the `lg` breakpoint the inspector is a full-screen overlay**,
  not a column: selecting an album opens it fixed over the board with its
  own scroll and a sticky "← Albums" bar; closing returns to the board.
  At `lg` and above it is the same aside as before (600 px, 720 px from
  `2xl`), unchanged.
- **The header flexes**: the filter nav scrolls horizontally if it must,
  the job-status segment shrinks (`min-w-0 flex-1`) instead of demanding
  600 px, and its text block hides below 480 px (dot, Stop and Settings
  stay). Card padding drops from `p-8` to `p-3` on small screens.
- **Inside the inspector**, cover fields go 2-up below `sm`, note/folder
  labels narrow from 128 px to 96 px, the pipeline steps become a
  horizontally scrollable flex row, the primary actions stack
  (Tag Editor / Run fixes, then Move full-width) with 44 px touch
  targets, and the sample-format pill hides below `sm` so track titles
  keep room.
- **Dialogs** cap at `92dvh` with internal scroll, so tall editors
  (Tag editor, Settings) stay reachable on short viewports.
- `overflow-x: clip` on `html, body` as a safety net against any
  remaining fixed-width element forcing sideways scroll.

No behaviour changes at desktop widths beyond the 720 px step moving
from 1600 px to the `2xl` breakpoint (1536 px).

## Consequences

- The full workflow — browse, select, inspect, run fixes, edit tags,
  move — is completable one-handed on a phone; nothing requires
  horizontal scrolling except the deliberately scrollable nav/steps rows.
- The inspector's selected state now also drives visibility on mobile,
  so closing it is deselecting (the board's ring highlight clears too).
