# D-180: Change 15 – motion tokens and gentle transitions

- **Status:** Accepted
- **Area:** UI
- **From:** Change 15 (UI-2) – Smooth interactions, Part A (not committed yet)
- **Recorded:** 2026-12-08

## Context

With pages changing in place ([D-179](D-179-change-15-pages-without-a-reload.md)), things
appeared and disappeared abruptly, and the sidebar snapped between its two widths. The design
system ([D-176](D-176-change-14-design-system-sidebar-layout-and-dark-mode.md)) had one
`--ts-transition` for hover colours and a few durations written out in `theme.css`.

## Decision

Motion is a token like colour and spacing: `--ts-motion-fast` (120 ms), `--ts-motion-base`
(200 ms), `--ts-motion-slow` (320 ms) and the curve `--ts-ease`, in `static/css/tokens.css`.
`theme.css` writes no duration of its own for a movement (the two endless loading loops, the
bar and the skeleton, keep theirs). What moves:

- a new page's content fades in (`.app-main.page-enter`);
- dialogs fade and rise as they open, their backdrop fades in; menus fade in;
- toasts slide in and fade out;
- the sidebar's width glides when it is collapsed or expanded (it was instant).

Things animate **on the way in only**: nothing that has been closed stays on screen in the way
of the next click. The existing `prefers-reduced-motion` rule switches every transition and
animation off for people who ask their system for reduced motion. The style guide has a
Motion section with the three durations.

## Consequences

- **Checked by:** [T-317](../testing.md#t-317), [T-322](../testing.md#t-322); [T-306](../testing.md#t-306) now waits for the sidebar's width to arrive
- **Cited in code:** [`static/css/tokens.css`](../../static/css/tokens.css), [`static/css/theme.css`](../../static/css/theme.css), [`static/js/app.js`](../../static/js/app.js), [`templates/styleguide.html`](../../templates/styleguide.html), [`apps/directory/services/styleguide.py`](../../apps/directory/services/styleguide.py)
