# ADR 0139: One separator setting, between values and inside them

- **Status**: Accepted
- **Date**: 2026-12-10
- **Extends**: 0037 (layout template), 0138 (fallback chains, Unknown folders)

## Context

Two places joined tag values with no control. Two tag chips side by side
in a row ran together with nothing between them (`2020Al`). And the spaces
inside a multi-word value (a band name like "The Beatles") always became
underscores, because `clean()` slugifies with `_` as its word separator —
so the names in folders and file names were stuck with that one character
in both roles.

## Decision

- **A library setting `separator`** (Settings → Library, stored as
  `library.separator`, default `_`, one to three characters, none of
  `/ \ : * ? " < > |`; a space is allowed). It applies everywhere values
  meet:
  - **Between values**: whenever two tag values render consecutively in
    any row — folder level, disc folder, file name — with no literal chip
    between them, they are joined with the separator instead of running
    together.
  - **Inside values**: a cleaned tag value (text and year formats) has its
    word joins rendered with the separator instead of `_`, so "The
    Beatles" follows the setting (`The_Beatles` by default, `The Beatles`
    with a space, `The-Beatles` with a dash).
- Literal chips are printed as typed and are never rewritten; the
  `Unknown` folder fill (0138) is a value like any other for joining.
- The watcher, the preview, Move to library and the Filenames step all
  render with the same setting, so what is previewed is what moves. The
  default `_` reproduces every existing name exactly.

## Consequences

- `[Year][Album]` in a folder level reads `2020_Al` by default and
  `2020 Al` with a space separator, with no literal chip needed.
- Changing the separator re-lays-out the library on the next full pass,
  like any template change; the editor preview shows it live.
