# D-178: Change 14 Part B – one page width, filter bar, Admin and emails in the new look

- **Status:** Accepted
- **Area:** UI
- **From:** Change 14 (UI-1) – New visual design, Part B (not committed yet)
- **Recorded:** 2026-12-07

## Context

Part A of Change 14 built the design system and reworked three pages
([D-176](D-176-change-14-design-system-sidebar-layout-and-dark-mode.md),
[D-177](D-177-change-14-week-tiles-approvals-counts-waiting-for-you.md)). After reviewing it
the owner approved Part B — the same look on every other page, the Django Admin, the 500 page
and the emails — and asked for two fixes: the content jumped sideways between pages (two
widths, centred), and the report filters were spread over two rows with mixed label styles.
Nothing about behaviour, permissions, URLs, numbers, downloads or email wording changes.

## Decision

**One page width.** Every page starts at the same left edge, right beside the sidebar, and has
the same maximum width: one `.app-main` rule with one token (`--ts-max-width`, 1400 px), not
centred. No page sets a width of its own (the `main_class` block and `app-main-wide` are gone).
Only visitors' pages (login, sign-up — no sidebar) are centred. Profile and the 403 / 404 pages
are ordinary pages now, not centred cards. This updates the layout part of D-176 (which had a
1200 px and a 1400 px width).

**Filter bar.** A page's filters are one component, `.filter-bar`: every filter is a
`.filter-field` with its label above the control in one label style, and the Apply button
(`.filter-actions`) is in the same row; the row wraps on small screens and stacks on phones.
The project search box sits in the bar like any other field (its list opens over the page; the
chosen projects are chips under it). Used by Reports → Project hours and Project budget, Team,
and Payroll (week records; Download all periods). The filters, their names and what they do
are unchanged (D-161, D-165).

**"Reports › Project hours" in the top bar.** The sidebar group's name is shown before the page
for the groups listed in `navigation.CRUMB_GROUPS` (Reports); it is text, not a link, because
the group has no page. The small "Reports" line above the two report headings is removed.

**Every other page** uses the shared components: zebra tables, empty states with an icon,
stat tiles for the report and Team summaries, breadcrumbs on detail pages (a person, a pay
period, an edit page), icons on back links. Element ids and wording are kept.

**Django Admin.** `static/css/admin.css` points the admin's own colour and font variables at
the tokens and nothing else, so the admin has the indigo brand, the Inter font, a "T" logo and
the same light and dark themes. It follows the theme chosen in the app's user menu
(`js/theme-init.js`); the admin's own theme button and `dark_mode.css` are not loaded. The
admin's layout and pages are not changed. This replaces the inline colours of
[D-104](D-104-django-admin-light-branding-only.md).

**500 page and emails.** They cannot load the stylesheets (the 500 page is shown without
static files, D-96; email programs need inline styles), so they write the tokens' values out:
the 500 page in light and dark by the system setting, the emails in light with the indigo
button and heading and Inter first in the font list. These are the only files with literal
colours, and a test keeps them equal to the tokens. Email wording, links and recipients are
unchanged (D-175).

## Consequences

- **Checked by:** [T-308](../testing.md#t-308), [T-309](../testing.md#t-309), [T-310](../testing.md#t-310), [T-311](../testing.md#t-311); [T-298](../testing.md#t-298) now covers every template and `admin.css`
- **Cited in code:** [`apps/directory/services/navigation.py`](../../apps/directory/services/navigation.py), [`static/css/admin.css`](../../static/css/admin.css), [`static/css/theme.css`](../../static/css/theme.css), [`templates/500.html`](../../templates/500.html), [`templates/admin/base_site.html`](../../templates/admin/base_site.html), [`templates/base.html`](../../templates/base.html), [`apps/notifications/templates/notifications/email/_base.html`](../../apps/notifications/templates/notifications/email/_base.html), [`apps/reports/templates/reports/project_hours.html`](../../apps/reports/templates/reports/project_hours.html)
