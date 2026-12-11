# ADR 0132: Tap-to-place in the library layout editor

- **Status**: Accepted
- **Date**: 2026-12-10
- **Extends**: 0037 (layout template), 0123 (mobile layout)

## Context

The Library tab's layout editor is built on HTML5 drag-and-drop: palette
chips are dragged into rows. Touch browsers do not fire HTML5 drag from
a finger, so on a phone the editor was unusable — tags could not be
placed at all, which defeats the editor's whole purpose (ADR 0037,
UC-13) on the device the owner actually carries.

## Decision

- **Tap-to-place joins drag-and-drop, it does not replace it.** Tap a
  palette tag (or an existing chip) to pick it up — it highlights and a
  "picked — tap a row box to place it there" hint with a Put back button
  appears — then tap a row box, or a chip in it, to place the picked tag
  there, in order. Tapping the picked chip again puts it back. With
  nothing picked, tapping a row selects its first chip as before.
- **Any tag can go in any row** — folder levels, the disc folder, or the
  file name — exactly as drag-and-drop allowed under ADR 0037. The
  template model, validation, and live preview are unchanged.
- Desktop drag-and-drop keeps working untouched; palette chips become
  real buttons (36px touch targets on small screens, chip remove buttons
  stay 24px+), and every row box is independently focusable/activatable.

## Consequences

- The full layout — including building a folder structure from scratch
  on a phone — is completable one-handed, extending ADR 0123's
  phone-usability rule to the last drag-only surface.
- Placement order is tap order within a row (append, or insert before
  the tapped chip), matching the drag drop positions.
