# ADR 0122: AcoustID identification, reviewed plan/apply, and the wider format seam

- **Status**: Accepted
- **Date**: 2026-12-09
- **Extends**: 0006 (status model), 0058/0059 (the audio seam), 0075 (fingerprints with fpscan)

## Context

The Fingerprints pipeline step writes `ACOUSTID_FINGERPRINT` tags (fpscan) but nothing ever
*uses* a fingerprint: an album with no usable tags and no Discogs release cannot be identified
without searching Discogs by hand, and `/api/run` refuses it (409) until one is assigned. The
audio seam also stops at FLAC and MP3, so M4A, Opus and Ogg files are invisible to the board,
the pipeline and the library watcher alike, even though fpscan itself reads M4A and Ogg.

## Decision

- **Identification is a lookup, separate from fingerprinting.** `POST /api/acoustid/identify`
  fingerprints each file (the existing tag, else fpscan's report, else fpcalc for what fpscan
  cannot decode — Opus), asks api.acoustid.org for the recording matches, votes for the
  MusicBrainz release those recordings belong to, and aligns the files to that release's tracks
  by recording ID, then by position when the remainders line up exactly. It writes nothing.
  When AcoustID has no usable result, a conservative fallback may align a file by an exact
  normalized title (including stripping one trailing parenthetical annotation) plus duration
  within five seconds; those matches are labelled `title` in the plan and still require the
  winning release to contain that recording.
- **Application is a reviewed plan.** The identify response is a plan: per-file tags (including
  the MusicBrainz IDs in the spellings the MusicBrainz assign already writes) and a target path
  in the bliss layout under the file's current root. `POST /api/plan/apply` is a dry-run unless
  `{apply: true}`; applying writes the tags, reads them back to verify, moves the file to its
  target without ever overwriting, and journals before/after values to `DATA_DIR/journal.jsonl`.
  A target that already exists refuses the file before anything is written.
- **The seam widens to M4A, Opus and Ogg.** `Mp4Audio` maps Vorbis-style keys onto iTunes atoms
  and freeform entries (MusicBrainz IDs under their Picard descriptions), `OggAudio` wraps the
  Vorbis-comment formats with a normalised info block, and `EXTENSIONS` grows accordingly.
  Everything already dispatching on `is_audio`/`open_audio` — board, pipeline, watcher — picks
  the new formats up without further changes.
- **Unorganized albums are visible.** `GET /api/organize/scan` lists albums whose tags cannot
  name them, whose folder is not the bliss album folder, or whose file names are not the bliss
  names, so an identify → plan → apply pass can be scoped to what is actually disorganized.
- The AcoustID key comes from `ACOUSTID_API_KEY` in the environment or the `acoustid_api_key`
  setting, like the Discogs key. The Docker image gains `libchromaprint-tools` for fpcalc.

## Consequences

- An album with no Discogs release can now be identified and organized headlessly (the weekly
  job that drives this API), with the same review-before-write discipline as the tag editor —
  stronger, in that the plan is a document that can be inspected and journalled. The inspector
  offers the same path in the UI ("Identify by fingerprint"), and the Discogs/MusicBrainz
  dialogs link to it for albums whose tags cannot be searched by (ADR 0128).
- The Discogs pipeline's own steps still write immediately on *Run fixes*; the plan/apply path
  is the supervised route, the UI_run remains the interactive one.
- fpscan still does not decode Opus; those files identify through fpcalc, whose fingerprints
  differ in a few tenths of a percent of bits, well inside AcoustID's tolerance (ADR 0075).
- M4A covers round-trip through `covr` as front covers (MP4 has no picture types); Ogg/Opus
  covers ride in `METADATA_BLOCK_PICTURE`, as they do in FLAC.
