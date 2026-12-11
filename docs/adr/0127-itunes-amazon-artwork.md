# ADR 0127: iTunes and Amazon join the artwork sources

- **Status**: Accepted
- **Date**: 2026-12-09
- **Extends**: 0124 (artwork acquisition)

## Context

After ADR 0124 the suggestion sources were Cover Art Archive, Discogs and
the two cover boards. For the AC/DC staging album none of them held more
than 500px — that pressing's CAA front *is* a 500px image and Discogs
serves 500/600px thumbnails through its `rs:fit` URLs — and the minimum
cover rule (1400px) stayed unmet. Two storefronts carry the same album at
real size and are reachable without accounts: the iTunes Search API, and
Amazon's storefront search pages.

## Decision

- **iTunes** (`itunes`): the public Search API (`entity=album`), best
  title/artist match first. `artworkUrl100`'s CDN path serves other sizes
  by suffix rewrite; 1200x1200bb is requested first, 600x600bb as the
  fallback. Front covers only — iTunes has no back scans in this API.
- **Amazon** (`amazon`): Amazon Music's own pages are a JS app with no
  server-rendered artwork (checked 2026-12-09: album and search pages
  return a 25KB shell, the API guesses 404), so the source is the
  storefront search (`amazon.de`, which serves full HTML): product
  images are rewritten to their `_SX1600_` full-size form, deduped, and
  downloaded like the board candidates. Fronts only.
- Both join the existing pipeline unchanged: hash dedupe, pixel-size
  ranking, owner picks, apply through the normal write path. A blocked
  or empty source simply contributes nothing, as the boards already do.

## Consequences

- Pressings whose CAA/Discogs art is small usually have a 1200px iTunes
  front; Amazon product shots are larger still but are product photos
  (spine/box sometimes visible), so they rank by size like everything
  else and the owner judges.
- Amazon's page scraping is the most fragile source yet: a markup change
  or a bot wall makes it silently return nothing. It must never break
  the other sources.
- No API keys anywhere: both sources are keyless public endpoints.
