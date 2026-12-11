# ADR 0133: A partial or open pipeline step opens its details and its fix

- **Status**: Accepted
- **Date**: 2026-12-10
- **Extends**: 0051 (run a single step), 0054 (steps and partial), 0123 (mobile layout)
- **Supersedes in part**: 0051's double-click as the only visible way to reach a single-step run

## Context

A yellow step is done but partial ([0054](0054-album-status-and-steps-consolidated.md)): the
Lyrics step with some plain-text tracks, or Tags and cover with a cover below the minimum size.
The only way to run just that step was double-clicking the circle — invisible on touch, where a
double tap also fights the click that marks tracks. And the two partial cases need different
fixes: Lyrics can be re-run to look for a synced version, while running Tags and cover does not
enlarge or replace a small cover; that one is fixed with artwork.

## Decision

- **Tapping or clicking a partial (yellow) or open (white) step opens a details dialog** for
  that stage. A done-and-green step keeps the old behaviour: clicking it marks its tracks.
  The dialog states the stage's status (counts and the tracks that fail it, for Lyrics the
  plain-text tracks), what running the step does and — where it matters — what it does not do
  (the Tags step does not fix a small cover).
- **The dialog offers the individual fix**: *Run only this step* where the run rules allow it
  ([0051](0051-run-a-single-pipeline-step.md): the measuring steps also on a `needs` album, the
  others not, one job at a time), and *Find artwork* for the small-cover partial, which closes
  the dialog and opens the artwork suggestions. A *Show tracks* button returns to the marked
  track list. The button is disabled with the reason when a run would be refused.
- **Double-click still runs a done step directly** on desktop; for partial/open steps the
  dialog button is the deliberate path, one tap on mobile. The tooltip says so.
- Step colours, the partial rules, statuses and the run endpoint are unchanged; this is the
  affordance, not the model.

## Consequences

- Every yellow step explains itself and carries its own fix, on desktop and phone alike;
  the cover-size partial points at artwork instead of a misleading re-run.
- The track marking of [0051](0051-run-a-single-pipeline-step.md) is one button away in the
  dialog (*Show tracks*) and unchanged for green steps.
