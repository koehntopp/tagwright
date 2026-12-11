# ADR 0125: Dynamic range for Opus goes through a transcode and the JSON report

- **Status**: Accepted
- **Date**: 2026-12-09
- **Extends**: 0036 (pipeline steps), 0122 (wider format seam)

## Context

The format seam (ADR 0122) made Opus files visible to the board, the
pipeline and the watcher, but step 1 handed the whole album folder to
`drcalc --write-tags`, and drcalc cannot decode Opus: an Opus (or mixed)
album failed the step with "no supported audio files found" and got no DR
tags at all.

## Decision

- **Albums without Opus keep the direct path**: `drcalc --write-tags
  --quiet --album overall`, byte-for-byte as before.
- **Albums with Opus tracks** are measured in report mode instead:
  non-Opus tracks from `drcalc -f json --album overall`, Opus tracks
  transcoded to 16-bit PCM WAV by ffmpeg into a scratch directory and
  measured by the same JSON report. Tags are then written through the
  audio seam (`DYNAMIC_RANGE`, `ALBUM_DR` as two-digit strings), so
  Vorbis, MP4 freeform and ID3 TXXX spellings all come from one place.
- **The album value is drcalc's own rule** — round-half-to-even of the
  mean of the *rounded* track DRs, zeros excluded, never written when no
  track measured — computed over every measured track, so a mixed album
  gets one consistent ALBUM_DR.
- A track that cannot be measured (< 12 s, decode failure) leaves the
  value unwritten and the step reports the failures at the end, matching
  the existing partial-failure behaviour.
- The runtime image gains `ffmpeg` for the transcode.

## Consequences

- Opus and mixed albums complete the DR step; their step status reflects
  real measurements instead of a permanent failure.
- The transcode is decode-only (samples are untouched by the 16-bit WAV
  intermediate for measurement purposes; drcalc's algorithm works on the
  decoded signal either way), and the scratch files are deleted with the
  run. Transcoding is **one track at a time**, measured and deleted
  before the next: an album transcoded whole is hundreds of MB (a
  5-minute track alone is ~60MB), past the runtime image's 64M `/tmp`
  tmpfs — the first implementation died on track 2 with "No space left
  on device" in staging, where the smoke test's host `/tmp` never showed
  it.
- The fingerprint step has the analogous gap (fpscan does not decode
  Opus); identification already falls back to fpcalc (ADR 0122), and
  covering Opus in the fingerprint *write* path is left as future work.
