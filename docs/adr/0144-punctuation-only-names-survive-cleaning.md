# ADR 0144: Punctuation-only names survive cleaning

- **Status**: Accepted
- **Date**: 2026-12-10
- **Extends**: 0010 (bliss file naming; `clean()` stays as it is, with this one exception)

## Context

An artist named `!!!` (Chk Chk Chk) produced an empty artist segment:
`clean()` slugifies with `_` as separator, and slugify drops every
non-alphanumeric character, so a punctuation-only value cleaned to
nothing and the folder became `/Louden_Up_Now_…` with no artist at all.
The inspector therefore appeared to say the album had no artist.

## Decision

- **`clean()` keeps a punctuation-only value**: when slugifying (and
  sanitizing) leaves nothing but the input had non-whitespace content,
  the sanitized original text is returned instead of an empty string.
  `!!!` stays `!!!` in folder and file names, in the chip template, the
  string template and the bliss paths alike.
- Everything else about `clean()` is unchanged — values that sanitize
  to nothing because every character is path-forbidden (`???`) still
  clean to empty and follow the existing empty rules (folder `Unknown`
  under [0138](0138-optional-fallback-chains-and-unknown-folders.md),
  file-name unplaced under [0010](0010-bliss-file-naming.md)).

## Consequences

- Existing libraries are unaffected: every name that cleaned to a
  non-empty value before cleans identically now; only values that used
  to vanish keep their punctuation.
- An album artist of `!!!` now forms its own folder level `!!!/` instead
  of an anonymous `/Album/` path.
