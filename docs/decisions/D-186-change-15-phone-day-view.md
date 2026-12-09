# D-186: Change 15 – phone day view of the weekly grid

- **Status:** Accepted
- **Area:** UI
- **From:** Change 15 (UI-2) – Smooth interactions, Part B (not committed yet)
- **Recorded:** 2026-12-08

## Context

On a phone the weekly grid was a wide table that scrolled sideways
([D-110](D-110-comfort-and-accessibility.md)): entering a day meant scrolling to it and
losing sight of the total. The owner asked for one day at a time with previous / next day and
the week total always visible, with the same data and rules.

## Decision

Below 576 px the grid shows three columns — the row, **one day**, the row's total — under a
bar with **previous / next day**, the day's name and the **week total**, which stays in view
while the page scrolls.

- **Which day:** today in the current week, otherwise Monday; the day chosen is kept when the
  grid is drawn again and after Save draft on the same page.
- **Only what is shown changes.** `grid.js` sets a class and `data-day-shown` on the table and
  CSS hides the other day columns. Every day's fields stay in the form, so saving, autosave
  ([D-181](D-181-change-15-autosave-on-the-weekly-grid.md)), fill across and every rule work exactly as on a wide screen. Opening a day from
  an error message, and the keyboard's Left / Right, switch to that day.
- **Every grid:** the employee's own week, read-only weeks, and a manager's edit.
- **Without JavaScript** the table scrolls sideways with the first column fixed, as before.
- On a wider screen the bar is hidden and all seven days show.

## Consequences

- **Checked by:** [T-333](../testing.md#t-333), [T-337](../testing.md#t-337); [T-167](../testing.md#t-167) updated (the sideways scroll is the no-script fallback now)
- **Cited in code:** [`apps/timesheets/static/timesheets/grid.js`](../../apps/timesheets/static/timesheets/grid.js), [`apps/timesheets/templates/timesheets/_grid.html`](../../apps/timesheets/templates/timesheets/_grid.html), [`static/css/theme.css`](../../static/css/theme.css)
