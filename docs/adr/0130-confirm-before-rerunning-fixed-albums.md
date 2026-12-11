# ADR 0130: Ask before re-running fixes on an already-fixed album

- **Status**: Accepted
- **Date**: 2026-12-09
- **Extends**: 0050 (optional steps), 0051 (single-step runs)

## Context

An album at status `fixed` already passes every required pipeline step.
Pressing **Run fixes** nevertheless re-ran the whole pipeline
immediately — recomputing dynamic range, ReplayGain, fingerprints, tags,
lyrics and filenames for an album that needed none of it. The user
reported spending minutes watching a no-op (or worse, a tag-rewriting)
run they never meant to start.

## Decision

- **A whole-pipeline run on a `fixed` album asks first.** Both entry
  points that call it — the inspector's Run fixes button and the Missing
  note's Run fixes shortcut — go through the page-level run handler,
  which opens a confirmation dialog naming the album, its 6/6 state, and
  the consequence ("may change nothing, rewrite tags, or fail"). The
  backend `/api/run` contract is unchanged; the guard is in the UI,
  where the status is already known.
- **Single-step runs never ask.** Double-clicking one pipeline step is
  an explicit choice to recompute that step, so it runs directly, as
  before (ADR 0051).
- **Albums that are not `fixed` are unaffected** — `needs` stays blocked
  by the existing guards, `ready` (incomplete) runs immediately.

## Consequences

- An accidental tap on a finished album costs one Cancel press instead
  of a full pipeline run; a deliberate rerun is still two taps.
- The confirmation is advisory, not a server rule: API callers (the
  weekly job) can still run any album directly, which is what we want.
