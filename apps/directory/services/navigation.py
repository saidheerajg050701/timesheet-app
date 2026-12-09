"""The sidebar (Change 14, D-176): its groups and items, and which page is the current one.

Which items a person gets comes only from permissions.menu_for — this module adds labels,
icons and order, never a permission. The pages themselves check access on the server; hiding
an item is never the only protection (B.8).
"""

from dataclasses import dataclass

from django.urls import reverse


@dataclass(frozen=True)
class Item:
    label: str
    icon: str  # a Lucide icon in static/vendor/lucide/sprite.svg
    url_name: str
    need: str = ""  # the menu_for key that allows it; "" = everyone
    also: tuple = ()  # other pages of the same section (it stays highlighted there)
    badge: str = ""  # a menu key holding a count to show, e.g. open change requests
    dom_id: str = ""


GROUPS = (
    (
        "My work",
        (
            Item("Dashboard", "layout-dashboard", "home"),
            Item("Timesheets", "calendar-days", "timesheets", also=("timesheet_week",)),
            Item("Requests", "inbox", "requests"),
        ),
    ),
    (
        "Team",
        (
            Item("Team", "users", "team", "team", ("team_member", "team_member_week")),
            Item(
                "Approvals",
                "circle-check-big",
                "approvals",
                "approvals",
                ("approval_detail", "approval_week_edit"),
            ),
            Item(
                "Change requests",
                "file-pen-line",
                "request_inbox",
                "approvals",
                ("request_detail", "request_edit"),
                badge="open_requests",
                dom_id="menu-change-requests",
            ),
        ),
    ),
    (
        "Reports",
        (
            Item("Project hours", "chart-column", "project_hours", "reports"),
            Item("Project budget", "wallet", "project_budget", "costs"),
        ),
    ),
    (
        "Payroll",
        (
            Item("Pay periods", "banknote", "payroll", "payroll", ("payroll_period",)),
            Item("Pending approvals", "clock-alert", "payroll_pending", "payroll"),
            Item("Corrections", "history", "payroll_corrections", "payroll"),
        ),
    ),
    (
        "Admin",
        (
            Item("Admin site", "settings", "admin:index", "admin"),
            Item("Style guide", "palette", "styleguide", "admin"),
        ),
    ),
)


# Groups whose name is shown before the page in the top bar, e.g. "Reports › Project hours"
# (D-178). The group has no page of its own, so it is text, never a link.
CRUMB_GROUPS = frozenset({"Reports"})


def sidebar(menu, current=""):
    """{"groups": [...], "current": the item of the page being shown or None}.

    `menu` is permissions.menu_for(employee) (plus open_requests); `current` is the page's
    URL name. A group with no allowed item is left out.
    """
    groups, here = [], None
    for label, items in GROUPS:
        allowed = []
        for item in items:
            if item.need and not menu.get(item.need):
                continue
            entry = {
                "label": item.label,
                "icon": item.icon,
                "url": reverse(item.url_name),
                "active": current == item.url_name or current in item.also,
                "is_index": current == item.url_name,
                "badge": menu.get(item.badge) if item.badge else None,
                "dom_id": item.dom_id,
                "group": label if label in CRUMB_GROUPS else "",
                # The Django Admin is its own site: its link loads a whole page (D-179).
                "outside": item.url_name.startswith("admin:"),
            }
            if entry["active"]:
                here = entry
            allowed.append(entry)
        if allowed:
            groups.append({"label": label, "items": allowed})
    return {"groups": groups, "current": here}
