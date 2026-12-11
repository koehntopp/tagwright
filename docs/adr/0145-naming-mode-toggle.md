# ADR 0145: A toggle between the chip layout and the string template

- **Status**: Accepted
- **Date**: 2026-12-10
- **Extends**: 0037 (layout template), 0143 (string naming template)
- **Supersedes in part**: 0143's "empty string means the chip template" rule

## Context

The string template was trialled on its own branch with the chip editor
replaced outright. The owner wants both editors in one Library tab,
switched by a toggle, so the two naming strategies can be compared on
the phone — and kept side by side — without losing either layout.

## Decision

- **A `template_mode` setting (`chips` | `string`, default `chips`)**
  selects which engine renders: the chip template, or the string
  template of [0143](0143-string-naming-template-branch.md). Both
  templates are stored side by side (`library.template` and
  `library.template_string`); switching mode preserves the other one's
  text. String mode with an empty template string falls back to chip
  rendering, as in 0143.
- The Library tab gains a colour-coded segmented toggle — **Chips**
  (sky) ⇄ **Template string** (violet) — above the editor that belongs
  to the selected mode. The string editor carries its branch features:
  multi-line textarea with no clear button, tap-to-insert tag buttons,
  double-tap for an optional block, worked examples.
- The same tab's Apply checkbox becomes a colour-coded
  **Dry-run** (amber) ⇄ **Apply changes** (emerald) toggle, carried over
  from the trial branch; the mode toggle and this one are the combined
  settings surface of the merged branches.
- Planner, watcher, preview (including the example album), Move to
  library and the Filenames step all honour the mode; an invalid mode
  value is refused (400) like other bad library settings.

## Consequences

- Flipping the toggle is the whole migration between naming strategies;
  the preview shows the selected engine's output immediately.
- The trial branch's UI lessons (textarea, double-tap optional,
  Dry-run toggle) survive on the main line alongside the chip editor's.
