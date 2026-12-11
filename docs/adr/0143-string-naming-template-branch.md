# ADR 0143: String naming template as a branch experiment

- **Status**: Accepted (empty-means-chips superseded by the explicit mode toggle in [0145](0145-naming-mode-toggle.md))
- **Date**: 2026-12-10
- **Branch**: `feat/string-template-naming` (owner-requested trial; the chip template on the main line is unchanged)
- **Extends**: 0037 (layout template), 0139 (separator)

## Context

The chip editor ([0132](0132-tap-to-place-layout-tags.md) and friends) is
the current naming system and stays as-is. The owner wants to trial the
string-template naming strategy used by other music organizers —
placeholders in `%percent signs%`, `{braced}` optional blocks, `/`
between path segments — on a branch, without disturbing the chip system.

## Decision

- **A second naming engine lives beside the chip template.**
  `library.template_string` in settings; empty (the default) means the
  chip template renders exactly as before. Non-empty, the string
  template drives the planner, the watcher, the preview, Move to library
  and the Filenames step instead.
- **Format**: `%tag` placeholders with no closing `%` (the name ends at
  the first non-letter; case-insensitive; the palette keys under their
  usual short names — `%albumartist`, `%artist`, `%album`, `%year`,
  `%originalyear`, `%disc`, `%track`, `%title`, `%version`,
  `%albumversion`, `%catalog`, plus the rest of the palette);
  `{...}` blocks, nestable, dropped whole when any placeholder inside
  them resolves empty; `/` separates folder segments from the file name.
  Empty segments are skipped. `%track` zero-pads to two digits,
  `%disc` is a plain integer, `%year`/`%originalyear` are the first
  four characters of the date. Values are cleaned and separator-joined
  exactly like chip values (0139); literal text is printed as typed.
  Unknown placeholders, stray `%` and unbalanced braces are validation
  errors.
- **No `Unknown` fill and no fallback chains in string mode**: it is the
  pure string strategy for comparison. An all-empty render leaves the
  file unplaced.
- The branch is a trial: nothing merges to the main line without the
  owner's verdict after phone testing.

## Consequences

- One settings text field replaces the chip editor on this branch;
  deleting the setting (empty string) restores chip behaviour with the
  stored chip template intact.
- The disc folder is expressed inline (`{Disc %disc/}`) instead of as a
  separate row; whether that reads better on a phone is what the trial
  decides.
