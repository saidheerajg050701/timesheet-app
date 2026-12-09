# D-176: Change 14 – design system, sidebar layout and dark mode

- **Status:** Accepted
- **Area:** UI
- **From:** Change 14 (UI-1) – New visual design, Part A (`4bb6c6f`)
- **Recorded:** 2026-12-07

## Context

Since Change 1 the app had one theme stylesheet with a first set of tokens, a blue top
navigation bar, the light theme only and system fonts
([D-100](D-100-modern-ui-one-theme-stylesheet.md)–[D-103](D-103-charts-use-the-tokens.md)).
The owner asked for a clean corporate look: a left sidebar grouped by role, an indigo brand
colour, dark mode, a modern font and one icon set, with every component styled once and
reused — and **no change in behaviour**: same permissions, URLs, numbers, downloads and email
content. The work is in two parts: Part A (this decision as built) covers the design system,
the layout, the components, the style guide and three key pages (weekly grid, Approvals,
Dashboard); Part B applies the same look to every other page, the Django Admin and the emails.
It updates D-100 (where the tokens live, the font) and D-103 (how charts get their colours).

## Decision

**Tokens.** `static/css/tokens.css` (loaded after Bootstrap, before `theme.css`) holds every
design token as a CSS custom property `--ts-*`: the indigo brand scale (accent `#4f46e5`),
neutrals, surfaces and borders, the meaning colours (success, danger, warning, info — each as
a solid fill, a text colour, a soft background and a border), the eight status tones of
[D-102](D-102-one-status-badge-component.md) (unchanged: one tone per status everywhere),
chart colours, type sizes and weights, spacing, radius, shadows, the focus ring, motion and
layout sizes. Light values are on `:root, [data-bs-theme="light"]`, dark values on
`[data-bs-theme="dark"]` — Bootstrap 5.3's own switch, so any element can carry a theme.
`static/css/theme.css` only maps the tokens onto Bootstrap's variables and styles the
components. **Rule: no literal colour in `theme.css` or in a page template — only tokens; a new
colour is first a token with a light and a dark value.** Every text/background pair is WCAG
2.1 AA (4.5:1) in both themes.

**Font and icons, vendored (no CDN, no build step).** Inter 4.1 (variable font,
`static/vendor/inter/`, SIL Open Font License 1.1) through one `@font-face` in `tokens.css`,
with the system font as fallback. Lucide 0.460.0 (ISC licence) as one sprite,
`static/vendor/lucide/sprite.svg`, holding only the icons the app uses; pages show an icon
only through `templates/includes/icon.html`, always next to a text label or with an
`aria-label`. Licences are saved beside the files and listed in `static/vendor/README.md`.

**Layout** (`templates/base.html`). A left **sidebar** (`templates/includes/sidebar.html`)
with the groups My work (Dashboard, Timesheets, Requests), Team (Team, Approvals, Change
requests with the open count), Reports (Project hours, Project budget), Payroll (Pay periods,
Pending approvals, Corrections) and Admin (Admin site, Style guide). Its structure is
`apps/directory/services/navigation.py` → `sidebar(menu, current)`: labels, icons and order
only — which items a person gets still comes from `permissions.menu_for`, and every page keeps
its own server-side check. A group with no allowed item is not shown. From 992 px the sidebar
is a column that one button collapses to icons (labels stay for screen readers); below that it
is a slide-in menu (Bootstrap offcanvas: focus trap, Escape, tap outside). A compact **top
bar** shows where you are (the section, then the page — the breadcrumb) and the **user menu**
(name, Employee ID, job title and team; Profile; Theme; Log out). A skip link leads to
`<main id="main">`. Visitors (login, sign-up) get the top bar without a sidebar. Every page
extends `base.html`, so all pages have the layout; Part B reworked the remaining pages and
set one page width for all of them ([D-178](D-178-change-14-part-b-one-page-width-filter-bar-admin-and-emails.md)).

**Dark mode.** The theme follows the system setting (`prefers-color-scheme`); the user menu
offers System / Light / Dark, remembered per browser in `localStorage` (`ts-theme`; nothing is
stored on the server). `static/js/theme-init.js` runs in `<head>` and sets
`data-bs-theme` on `<html>` before the page paints; `static/js/app.js` handles the menu and
announces a change with the `ts:themechange` event. The collapsed sidebar is remembered the
same way (`ts-sidebar`).

**Components**, each styled once in `theme.css` and shown on the style guide: buttons; form
fields, selects and the project search box; cards and stat tiles
(`includes/stat_tile.html`); status badges; tables (sticky header in `.table-scroll`,
`.table-zebra`, `.table-compact`, right-aligned numbers); filter tabs and tabs; dialogs and
the ⋮ row menu; empty states (`includes/empty_state.html`: icon, message, next action);
pagination; a loading bar while HTMX waits, spinner and skeleton. **Messages after an action
are toasts** in a fixed area at the bottom right instead of banners at the top of the page:
rendered by the server with `role="alert"` (so they work without JavaScript), success and
info leave after 6 seconds, warnings and errors stay until closed. Notes that belong to a page
(the deadline, an open change request) stay inline alerts.

**Charts.** `static/js/charts.js` reads the chart tokens, sets Chart.js defaults and
re-colours every chart on the page when the theme changes; the four chart scripts ask
`TS.chartTheme()` instead of each reading the tokens.

**Style guide.** `/styleguide/` (URL name `styleguide`), admins only (`permissions.is_admin`;
403 for everyone else), linked under Admin: every colour token, type size, spacing, radius,
shadow and icon — read from the real files by `apps/directory/services/styleguide.py` — and
every component and status badge in a light and a dark pane side by side. It is the reference
for future work.

**Accessibility.** AA contrast in both themes (tested from the tokens), one visible focus ring
on every control, keyboard-usable sidebar and menus, `prefers-reduced-motion` switches
animations off, existing labels and aria attributes kept.

**Tests and tooling.** Existing tests keep their meaning; only locators that named the old top
menu or page-wide text changed (`tests/e2e/test_auth.py`, `tests/e2e/test_reports.py`,
`tests/site/test_ui_theme.py`, `tests/payroll/integration/test_payroll_register.py`).
`scripts/visual_review` takes every page in light and dark at desktop and phone width.

**Updated later:** Change 15 keeps this layout and makes it continuous: pages change without a full reload and every page script is loaded once in `base.html` and starts through `TS.onPage` ([D-179](D-179-change-15-pages-without-a-reload.md)); motion became tokens and the sidebar's collapse is animated ([D-180](D-180-change-15-motion-tokens-and-transitions.md)).

## Consequences

- **Checked by:** [T-157](../testing.md#t-157), [T-159](../testing.md#t-159), [T-296](../testing.md#t-296), [T-297](../testing.md#t-297), [T-298](../testing.md#t-298), [T-299](../testing.md#t-299), [T-300](../testing.md#t-300), [T-305](../testing.md#t-305), [T-306](../testing.md#t-306)
- **Cited in code:** [`apps/analytics/static/analytics/dashboard.js`](../../apps/analytics/static/analytics/dashboard.js), [`apps/analytics/static/analytics/team.js`](../../apps/analytics/static/analytics/team.js), [`apps/directory/context_processors.py`](../../apps/directory/context_processors.py), [`apps/directory/services/navigation.py`](../../apps/directory/services/navigation.py), [`apps/directory/services/permissions.py`](../../apps/directory/services/permissions.py), [`apps/directory/services/styleguide.py`](../../apps/directory/services/styleguide.py), [`apps/directory/views.py`](../../apps/directory/views.py), [`apps/reports/static/reports/budget.js`](../../apps/reports/static/reports/budget.js), [`apps/reports/static/reports/report.js`](../../apps/reports/static/reports/report.js), [`scripts/visual_review/test_screenshots.py`](../../scripts/visual_review/test_screenshots.py), [`static/css/theme.css`](../../static/css/theme.css), [`static/css/tokens.css`](../../static/css/tokens.css), [`static/js/app.js`](../../static/js/app.js), [`static/js/charts.js`](../../static/js/charts.js), [`static/js/theme-init.js`](../../static/js/theme-init.js), [`templates/base.html`](../../templates/base.html), [`templates/includes/empty_state.html`](../../templates/includes/empty_state.html), [`templates/includes/icon.html`](../../templates/includes/icon.html), [`templates/includes/sidebar.html`](../../templates/includes/sidebar.html), [`templates/includes/stat_tile.html`](../../templates/includes/stat_tile.html), [`templates/styleguide.html`](../../templates/styleguide.html), [`templates/styleguide/_components.html`](../../templates/styleguide/_components.html)
