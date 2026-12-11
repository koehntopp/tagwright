# ADR 0136: The three-tap cycle lives on the palette; a placed tap toggles optional

- **Status**: Accepted
- **Date**: 2026-12-10
- **Extends**: 0132 (tap-to-place), 0134 (optional chip groups)
- **Supersedes in part**: 0135 (the placed-chip tap cycle)

## Context

ADR 0135 put select → optional → unselect on taps of placed chips. In use
that is backwards: the moment a chip needs its optional state decided is
when it is picked from the palette, before placing — and the picked-up
hint bar with its Put back button repeated what the chip's own highlight
already said.

## Decision

- **The palette carries the three-tap cycle.** Tapping a palette tag once
  selects it (picked up, ready to place), a second tap selects it **as
  optional** (softer fill, dotted coloured outline), a third tap puts it
  back. The hint bar and its Put back button are gone; the chip's own
  state is the message. Placing works exactly as in
  [0132](0132-tap-to-place-layout-tags.md): tap a row, or a chip in it.
- **A tap on a placed chip toggles it between default and optional** (and
  selects it, so the editor panel stays reachable). Optional placed chips
  get the same softer fill and dotted outline. The × still removes a chip,
  and the panel checkbox can still clear the flag explicitly.
- Everything else stands: optional-group rendering and the invalid
  all-optional folder level (0134 as superseded by 0135), desktop
  drag-and-drop, and the template model.

## Consequences

- Building a `[tag]` group on a phone is: tap tag, tap tag again (dotted),
  tap row — repeat per chip, no panel trip and no bar to dismiss.
- The picked-up state is visible on the chip itself, including which of
  the two picked flavours (plain or optional) is armed.
