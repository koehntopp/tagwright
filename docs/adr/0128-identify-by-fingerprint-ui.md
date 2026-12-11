# ADR 0128: Identify-by-fingerprint in the UI

- **Status**: Accepted
- **Date**: 2026-12-09
- **Extends**: 0122 (the identification API)

## Context

ADR 0122 exposed AcoustID identification headlessly but no UI path used
it. An album whose tags are junk (`10521577A`, a resolver hash as the
artist) could not be identified from the web UI: the Discogs and
MusicBrainz dialogs search by the current tags, which is exactly the
data that is wrong, and the inspector's only route in was the pencil
badges. The fingerprint lookup was invisible where it was needed.

## Decision

- **The inspector offers "Identify by fingerprint"** next to the Discogs
  and MusicBrainz badges whenever either release ID is missing, and the
  no-Discogs-ID issue says the album can be identified by fingerprint
  instead of only by search.
- **The Discogs and MusicBrainz dialogs link to it** ("Tags too
  unreliable to search by?") at the top, so the dead-end search sees the
  fingerprint route without closing and hunting for it. The Tag Editor's
  Album tab does the same when neither ID is set.
- **The dialog reviews the ADR 0122 plan before applying**: winning
  release, confidence, recording/position/unmatched counts, and a
  per-file table (match method + score, tags to write, target path).
  Identify runs `POST /api/acoustid/identify`, then a dry-run
  `POST /api/plan/apply` surfaces collisions/failures in the table;
  Apply sends `{apply: true}` and closes on success. Unmatched files
  are shown and left untouched.

## Consequences

- A drawer album can be identified, tagged and filed into the organized
  layout from the phone in one dialog, with the same
  review-before-write discipline as the headless weekly job.
- The plan/apply journal remains the audit trail for UI-driven
  identifications, exactly as for API-driven ones.
