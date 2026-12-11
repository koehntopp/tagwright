# ADR 0129: General web image search joins artwork suggestions

- **Status**: Accepted
- **Date**: 2026-12-09
- **Extends**: 0124 (artwork acquisition), 0127 (iTunes/Amazon sources)

## Context

The front-cover menu carried two manual outbound links — MusicHoarders
and AlbumArtExchange — to the same boards the suggestion pipeline already
scrapes automatically. They duplicated the automated path and pushed the
owner out of the app for the long tail. The remaining gap is albums whose
known sources are all small (the AC/DC staging pressing: a 500px CAA
original, 500/600px Discogs thumbnails): general web image search often
holds a larger same-cover scan.

## Decision

- **General image search is a suggestion source, not a menu link.** When
  `TAGWRIGHT_IMAGE_SEARCH_URL` is set (our deployment: the homelab's
  SearXNG on the `search` bus, `http://searxng-search:8080/search`), the
  suggest pipeline queries it for `"<artist>" "<album>" album cover`
  (album-only retry), filters to raster image results from image engines,
  downloads up to four at ≥500px, and dedupes/ranks them with every other
  source. Unset endpoint = source absent, never a guessed public engine.
- **The cover menu's two board links are replaced** by one in-app
  "Search images" item that runs the same suggestion flow as the
  "Find front artwork" button. The boards remain suggestion sources;
  only the manual outbound links go.
- Candidates carry `source: "image-search"` and keep flowing through the
  reviewed pick/apply path — nothing auto-embeds.

## Consequences

- Long-tail pressings gain a large-cover chance without leaving the app,
  and the menu shrinks to Upload / Paste / Search images / Remove.
- General-web results are lower-trust than release-linked sources
  (wrong-pressing and fan-art hits exist); they rank by the same pixel
  size rule and the owner picks, with source labels visible.
- An SearXNG engine outage or a changed JSON shape makes this source
  quietly return nothing, like the boards; the release-linked sources
  are unaffected.
