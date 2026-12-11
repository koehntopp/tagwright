# ADR 0135: Tap cycle for placed chips; an all-optional folder level is invalid

- **Status**: Accepted (the placed-chip tap cycle is superseded by [0136](0136-palette-tap-cycle.md); the invalid folder level by [0138](0138-optional-fallback-chains-and-unknown-folders.md))
- **Date**: 2026-12-10
- **Extends**: 0132 (tap-to-place editor)
- **Supersedes in part**: 0134 (the folder-level skip rule)

## Context

Two corrections from using the editor on a phone. First, marking a chip
optional took a trip to the small checkbox in the editor panel; the tap
that selects a chip was wasted motion. Second, ADR 0134 made a folder
level of only optional chips silently disappear when empty — the owner
wants that shape refused instead: a level that can vanish entirely is a
mistake in the template, not a layout.

## Decision

- **Tapping a placed chip cycles**: first tap selects it (the editor
  panel as before), second tap makes it optional, third tap unselects it
  (the optional flag stays; the panel checkbox can still clear it).
  Tapping a chip while another chip is picked up still places the picked
  chip there, and tapping the picked chip still puts it back (0132).
  Desktop drag-and-drop is unchanged.
- **A folder level whose tag chips are all optional is invalid**:
  validation refuses the template (shown in the editor and the preview),
  and at render time an emptied level refuses placement like any empty
  component. The skip rule of [0134](0134-optional-layout-chip-groups.md)
  is gone. Optional groups elsewhere — inside a level with a required
  tag, in the file name, in the disc folder — are unchanged.

## Consequences

- Marking a `[track - ]` style group on a phone is three taps per chip,
  no scrolling to the panel needed.
- A template that relied on a vanishing folder level must put a required
  tag in that level (or remove the level); the preview shows the error
  before saving.
