# ADR 0124: Artwork acquisition gathers candidates from every reachable source

- **Status**: Accepted
- **Date**: 2026-12-09
- **Extends**: 0090/0091 (cover files), 0092/0096/0098/0099 (cover fields), 0116 (optional notes)

## Context

An album without a usable front cover blocks the move to the library, and
the only automated help was two manual search links in each cover field's
menu (MusicHoarders, AlbumArtExchange). The Discogs pipeline step resizes
whatever cover the files already carry but never fetches one, and the
MusicBrainz release an album is assigned to usually knows its Cover Art
Archive images — none of that was reachable without leaving the app.

## Decision

- **`GET /api/artwork/suggest?path=`** gathers cover candidates for one
  album from every source its tags can reach, in this order:
  Cover Art Archive front/back through its MusicBrainz release id
  (1200 px, falling back to 500 px), Discogs release images through its
  Discogs release id (primary = front, secondary = back, largest first),
  and the two cover boards by artist/album. Candidates are downloaded to
  measure and dedupe them by content hash, then ranked by pixel size.
- **`POST /api/artwork/apply`** embeds the one candidate the owner picked
  (`{path, url, kind?, type?, disc?}`), through the same write path as a
  manual upload: front replaces front/untyped in every file, other types
  append, library sidecars rebuild. Nothing is embedded automatically —
  the suggestion list is the automation, the pick stays the owner's,
  matching the plan/apply discipline of ADR 0122.
- Sources that cannot be reached (no ids on the album, board markup that
  changed, a missing Discogs key) are skipped silently and simply absent
  from the `sources` list; an empty result is a valid answer.

## Consequences

- An album identified through AcoustID/MusicBrainz (ADR 0122) usually has
  a Cover Art Archive front within one call; a Discogs-assigned album has
  its release's own scans. The manual board search remains as the long
  tail, now also harvested automatically.
- Board scraping is the fragile source: if a board changes its markup the
  extractor returns nothing and that source quietly disappears.
- Fetched candidates are resized to the configured maximum cover size on
  apply, like an upload (ADR 0016), and the minimum-cover rule still
  gates the move for anything too small that slips through.
