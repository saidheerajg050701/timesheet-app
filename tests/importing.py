"""Test helpers for an upload's column-matching step and its confirm (Change 18, D-210;
Change 22, D-229, D-233)."""


def choose(client, url, page, matching=None, orders=None):
    """On the match page: keep the proposed field of every column, except {heading: field} in
    `matching` ("" = Ignore); answer the date question with {field: "DMY"|"MDY"}. Returns the
    next page (the preview, the question, or the match page with its problems)."""
    if "columns" not in page.context:
        return page  # not a match page (an error before it, or another kind of import)
    matching = matching or {}
    data = {"sheet": page.context["sheet"]}
    for column in page.context["columns"]:
        data[f"column-{column['index']}"] = matching.get(column["heading"], column["chosen"])
    for name, order in {**page.context.get("orders", {}), **(orders or {})}.items():
        data[f"order-{name}"] = order
    return client.post(url, data)


def rematch(client, url, page):
    """On a preview: "Change column matching" — back to the match page with its choices
    (Change 22, D-229)."""
    data = {"sheet": page.context["sheet"], "rematch": "1"}
    data.update({f"column-{i}": c for i, c in enumerate(page.context["chosen"])})
    data.update({f"order-{n}": o for n, o in page.context["chosen_orders"].items()})
    return client.post(url, data)


def confirm(client, url, page):
    """Confirm a preview; a file with warnings with "I have checked this" ticked (D-233)."""
    data = {"confirm": "1", "payload": page.context["payload"]}
    if page.context.get("warnings"):
        data["checked"] = "1"
    return client.post(url, data, follow=True)
