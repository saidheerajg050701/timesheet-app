# D-182: Change 15 – keyboard in the grid and the shortcuts dialog

- **Status:** Accepted
- **Area:** UI
- **From:** Change 15 (UI-2) – Smooth interactions, Part A (not committed yet)
- **Recorded:** 2026-12-08

## Context

The weekly grid could be used with Tab and Enter only: 7 Tab presses per row. The owner asked
for arrow keys between cells, Enter to open a day, Esc to close dialogs and menus, and a help
dialog on `?`.

## Decision

**In the weekly grid** (editable or read-only, every page that shows it): ← / → move to the
day before / after in the same row, ↑ / ↓ to the same day one row up / down, Home / End to the
first / last day of the row; at an edge the focus stays. Cells with nothing to open are
skipped. Enter opens the day — the cell is a button, as before
([D-106](D-106-weekly-grid.md)). The keys only act while a day cell has
the focus and no Ctrl / Alt / ⌘ / Shift is held, so the browser's own shortcuts keep working.

**Esc** closes a dialog and gives the focus back to the cell (the browser's `<dialog>`), and
closes a menu (Bootstrap) — existing behaviour, now tested.

**Help.** `?` opens the "Keyboard shortcuts" dialog (`templates/includes/shortcuts.html`,
`static/js/keyboard.js`), but not while typing in a field (a question mark belongs in a
note) and not on top of another dialog. "Keyboard shortcuts" in the user menu opens it too,
so it can be found without knowing the key. A new shortcut is added to that dialog in the
same change.

## Consequences

- **Checked by:** [T-317](../testing.md#t-317), [T-322](../testing.md#t-322)
- **Cited in code:** [`apps/timesheets/static/timesheets/grid.js`](../../apps/timesheets/static/timesheets/grid.js), [`static/js/keyboard.js`](../../static/js/keyboard.js), [`templates/includes/shortcuts.html`](../../templates/includes/shortcuts.html), [`templates/base.html`](../../templates/base.html)
