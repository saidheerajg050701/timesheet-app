"""Test helper for the employees import's column-matching step (Change 18, D-210)."""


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
