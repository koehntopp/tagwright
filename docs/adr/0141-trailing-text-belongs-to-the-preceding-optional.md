# ADR 0141: Text after an optional tag belongs to it; text between optionals breaks the chain

- **Status**: Accepted
- **Date**: 2026-12-10
- **Extends**: 0134 (optional chip groups), 0138 (fallback chains)
- **Supersedes in part**: 0138's chain over a whole optional run

## Context

In the bliss file name `Disc_Track_Title`, the underscore between Disc
and Track is part of neither value — but when Disc is optional and empty,
its underscore must vanish with it, or file names start with `_`. Under
0138 the run Disc + Track (both optional) also chained as fallbacks, so
Track never printed when Disc was present: wrong for unrelated tags,
right for related pairs placed side by side.

## Decision

- **An optional run is made of units: an optional tag plus the literal
  text immediately following it** (whether or not that text chip is
  itself marked optional; literals before the first tag attach to the
  first unit). A unit prints only when its tag resolves — the text goes
  with it. A run of literals only still always prints.
- **Fallback chaining applies only between units with no text between
  their tags**: adjacent optional tags (Album artist, Artist with
  nothing between) chain, first resolving unit wins. Text between two
  optional tags separates them into independent units, each printing on
  its own when its tag resolves: `Disc_Track_` with both present prints
  both, with Disc empty prints only `Track_`, with both empty prints
  neither.
- The required-chip skip of [0140](0140-empty-required-tag-before-optional-is-skipped.md)
  is unchanged: any later resolving optional tag still qualifies.

## Consequences

- The bliss file name with optional Disc and Track chips needs no
  optional marking on its underscore text chips to behave: each
  underscore travels with the chip before it.
- Side-by-side optional tags of any kind chain (Disc next to Track with
  no text between prints only the first that resolves) — separation by
  text is how unrelated optionals coexist in one row.
