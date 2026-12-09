# D-185: Change 15 – command palette (⌘K / Ctrl+K)

- **Status:** Accepted
- **Area:** UI
- **From:** Change 15 (UI-2) – Smooth interactions, Part B (`2f94439`)
- **Recorded:** 2026-12-08

## Context

Getting to a page, a week, a project or a person took several clicks. The owner asked for a
command palette whose results are **strictly limited to what the user may already open**,
reusing `permissions.py`, with no new access; and decided that for a payroll user a person
opens the pay register filtered to them.

## Decision

**⌘K or Ctrl+K, or the Search button in the top bar**, opens a dialog
(`templates/includes/palette.html`, `static/js/palette.js`). What is typed is searched on the
server (`GET /search/?q=`, `directory/services/palette.py` → `search`), which answers with
links only. Up / Down choose, Enter or a click opens, Esc closes.

| Group | What is found | From | Opens |
|---|---|---|---|
| Pages | exactly the person's sidebar items, and Profile | `permissions.menu_for` + `navigation.sidebar` | the page |
| My weeks | the person's own recent weeks, by date or status | `weeks.my_weeks` | their week |
| Projects | by I-code or name (two letters or more) | `projects.search_projects` | Project hours for that project |
| People | by name or Employee ID (two letters or more) | see below | see below |

**People.** A manager finds their reporting tree and an admin everyone
(`permissions.team_scope`) → the Team member page. Payroll finds everyone → the latest
finished pay period's register with its Employee filter set, which payroll can open by hand
today. A payroll user who also manages gets their own reports through Team and everyone else
through the register. Everyone else finds no people. Never the viewer themselves; only names
and Employee IDs are shown — never pay.

**It finds, it never grants.** Every result is a link to a page that existed before, and that
page still checks access itself. A test opens every result for every role.

**Safety nets.** A result is an ordinary boosted link ([D-179](D-179-change-15-pages-without-a-reload.md)): no reload, the "leave without
saving?" question on unsaved changes, the login page when the login has expired (the search
request itself is covered too). The palette does not open on top of another dialog.

## Consequences

- **Changed by:** [D-190](D-190-refactor-r4b-any-os-task-runner.md) — a reopened palette starts empty (T-352)
- **Checked by:** [T-331](../testing.md#t-331), [T-332](../testing.md#t-332), [T-333](../testing.md#t-333), [T-336](../testing.md#t-336)
- **Cited in code:** [`apps/directory/services/palette.py`](../../apps/directory/services/palette.py), [`apps/directory/views.py`](../../apps/directory/views.py), [`apps/directory/urls.py`](../../apps/directory/urls.py), [`static/js/palette.js`](../../static/js/palette.js), [`templates/includes/palette.html`](../../templates/includes/palette.html), [`templates/includes/palette_results.html`](../../templates/includes/palette_results.html), [`templates/base.html`](../../templates/base.html)
