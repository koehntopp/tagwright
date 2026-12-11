# ADR 0138: Optional side-by-side tags are a fallback chain; an empty folder level is "Unknown"

- **Status**: Accepted
- **Date**: 2026-12-10
- **Extends**: 0134 (optional chip groups), 0137 (no tag twice in a box)
- **Supersedes**: 0134's all-tags-required group rule for runs with more than one tag, 0135's invalid all-optional folder level, and the folder-level half of the empty-tag rule in [0010](0010-bliss-file-naming.md)/[0037](0037-library-watcher-and-layout.md)

## Context

The owner placed Album artist and Artist side by side, both optional,
expecting "album artist if available, else artist, never both, else
Unknown". Under [0134](0134-optional-layout-chip-groups.md) that pair
printed both values concatenated when both were present and nothing when
either was missing; under [0135](0135-tap-cycle-and-invalid-optional-folder-levels.md)
the level was refused outright. A folder level that renders empty also
cannot be allowed to stand: it breaks the fixed-depth organization
structure the library is built on.

## Decision

- **An optional run is a fallback chain.** Consecutive optional chips
  print up to and including the first tag that resolves to a value (its
  own fallback field counts), plus any literal chips trailing that tag
  inside the run; later tags in the run print nothing. Side-by-side
  related pairs — Album artist → Artist, Original year → Year, in the
  order placed — therefore yield exactly one value. A run with no tag at
  all still always prints, and a single optional tag behaves as before:
  present or omitted, literals in its run with it. The `{year-}` pattern
  (optional Year, optional " - ", required Album) is unchanged.
- **A folder level is never empty.** A required chip in a folder level
  whose tag is empty (or cleans to empty) contributes `Unknown` in place,
  preserving neighbouring literals and chips; a level whose optional
  chips all drop renders `Unknown` whole. A file is never unplaced for a
  folder-level reason. An all-optional folder level is valid again —
  [0135](0135-tap-cycle-and-invalid-optional-folder-levels.md)'s refusal
  is superseded.
- **File names and the disc folder keep the old rule**: an empty required
  tag there still leaves the file unplaced (0010), and an emptied disc
  folder still means no disc subfolder. `Unknown` in a file name would
  collide across tracks; in a folder it cannot.

## Consequences

- `[Album artist][Artist]` both optional is the general "artist folder"
  now: preferred album artist, artist as fallback, `Unknown` last resort
  — and `[Original year][Year]` the same for a year level.
- Albums missing folder tags move into `Unknown` levels instead of
  staying unplaced; the watcher report no longer lists them as unplaced
  on folder grounds (file-name problems still list).
- The bliss default template is unchanged in output for complete tags;
  only its empty-tag behaviour changes (Unknown instead of unplaced).
