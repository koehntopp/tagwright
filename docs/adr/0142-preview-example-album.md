# ADR 0142: The layout preview falls back to an example album

- **Status**: Accepted
- **Date**: 2026-12-10
- **Extends**: 0037 (layout template preview)

## Context

The Library tab's preview shows what a template does to one real album of
the library ([0037](0037-library-watcher-and-layout.md)). With no albums
in the library yet — a fresh install, or the staging stack — it could
only say "No albums in the library yet", leaving the editor blind at
exactly the moment a layout is being chosen for the first time.

## Decision

- **When the library index holds no items, the preview renders a
  synthetic example album instead**: three files of a made-up two-disc
  album (tracks 1–2 on disc 1, track 1 on disc 2) whose tags cover the
  whole palette. The example is labelled
  "Example" in the preview header, and a disc folder appears whenever
  the template has one. Real albums, when any exist, are always
  preferred — the example is only the empty-library fallback.
- Validation errors and warnings are reported exactly as before, ahead
  of any example rendering.

## Consequences

- Separator, optional-chain and Unknown behaviour can be explored in the
  preview before the first album lands in the library.
- The example's two-disc shape exercises the disc folder row by default;
  its file names in the preview are the template's output for the
  example tags, nothing more.
