# ADR 0126: Fingerprints for Opus tracks come from fpcalc, written through the seam

- **Status**: Accepted
- **Date**: 2026-12-09
- **Extends**: 0075 (fingerprints with fpscan), 0122 (identification fallback), 0125 (the DR analogue)

## Context

Step 3 handed the whole album folder to `fpscan --write-tags`, which
cannot decode Opus: on an Opus album it exited 1 having tagged nothing,
and the step failed. Identification (ADR 0122) already falls back to
fpcalc for Opus reads, but the *write* path had no such fallback, so
Opus albums could never carry `ACOUSTID_FINGERPRINT` from this step.

## Decision

- **The fpscan run stays as it is** for every format it can decode,
  album-wide, `--write-tags --quiet`.
- **Opus tracks the fpscan run left without a fingerprint** (either
  spelling counts as present, fpscan's own rule) are fingerprinted with
  `fpcalc -length 120` — the first 120 seconds, what AcoustID matches
  on — and tagged through the audio seam.
- An fpscan failure is an error only when it leaves untagged non-Opus
  tracks behind (an all-Opus album's expected exit 1 is covered by the
  fpcalc pass); a failed Opus track fails the step after the others are
  tagged, matching the existing partial-failure behaviour.

## Consequences

- Opus and mixed albums complete the fingerprint step; their tracks
  carry fingerprints the identification path can read back.
- fpcalc fingerprints differ from fpscan's by a fraction of a percent of
  bits, well inside AcoustID's tolerance (ADR 0075), and the two are
  never mixed on one file: an existing fingerprint is never recomputed.
- The image already installs `libchromaprint-tools` for the
  identification fallback (ADR 0122), so no Dockerfile change is needed.
