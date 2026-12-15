"""The guide for HR, shown inside the Admin (Change 22, D-234): docs/runbooks/maintaining-data.md
turned into a page, so there is one copy of it.

A small reader for the simple writing the guide uses — headings (#, ##, ###), paragraphs, lists
(- or 1.), **bold**, `code`, links to web pages and pictures on their own line. Everything is
escaped first; a link goes only to http(s) addresses; a picture only to the guide's pictures in
apps/directory/static/directory/guide/, which GitHub shows too. problems() finds writing this
reader doesn't know, and a test keeps the guide within it. No package is added.
"""

import re

from django.conf import settings
from django.templatetags.static import static
from django.utils.html import escape
from django.utils.safestring import mark_safe

PATH = settings.BASE_DIR / "docs" / "runbooks" / "maintaining-data.md"
TITLE = "How to keep the data up to date"
PICTURES = "../../apps/directory/static/"  # how the guide names a picture, from docs/runbooks/
PICTURE_DIR = settings.BASE_DIR / "apps" / "directory" / "static"
_PICTURE = re.compile(r"!\[([^\]]*)\]\(([^)\s]+)\)")
_LINK = re.compile(r"\[([^\]]+)\]\(([^)\s]+)\)")
_BOLD = re.compile(r"\*\*(.+?)\*\*")
_CODE = re.compile(r"`([^`]+)`")
_HEADING = re.compile(r"(#{1,3}) (.+)")
_BULLET = re.compile(r"- (.+)")
_NUMBERED = re.compile(r"\d+\. (.+)")
UNKNOWN = (
    ("```", "a code block"),
    ("|", "a table"),
    (">", "a quote"),
    ("  -", "a list inside a list"),
    ("####", "a fourth-level heading"),
)


def pictures(text=None):
    """[(alt, path under static/)] of the guide's pictures."""
    text = PATH.read_text(encoding="utf-8") if text is None else text
    return [(alt, path.removeprefix(PICTURES)) for alt, path in _PICTURE.findall(text)]


def _inline(text):
    """Escaped text with bold, code and links (http(s) only; other links stay text)."""
    text = escape(text)
    text = _CODE.sub(r"<code>\1</code>", text)
    text = _BOLD.sub(r"<strong>\1</strong>", text)

    def link(found):
        words, address = found[1], found[2]
        if address.startswith(("https://", "http://")):
            return f'<a href="{address}" rel="noopener">{words}</a>'
        return words

    return _LINK.sub(link, text)


def _picture(line):
    found = _PICTURE.fullmatch(line)
    if not found or not found[2].startswith(PICTURES):
        return None
    alt, path = escape(found[1]), found[2].removeprefix(PICTURES)
    return f'<figure class="guide-picture"><img src="{static(path)}" alt="{alt}"></figure>'


def _blocks(text):
    """Lines grouped into blocks: paragraphs, lists, headings and pictures."""
    blocks, current = [], []
    for raw in text.splitlines():
        line = raw.rstrip()
        if not line:
            if current:
                blocks.append(current)
                current = []
            continue
        starts_new = _HEADING.fullmatch(line) or _PICTURE.fullmatch(line)
        if starts_new and current:
            blocks.append(current)
            current = []
        current.append(line)
        if starts_new:
            blocks.append(current)
            current = []
    if current:
        blocks.append(current)
    return blocks


def _list(lines, pattern, tag):
    items = []
    for line in lines:
        found = pattern.fullmatch(line)
        if found:
            items.append(found[1])
        elif items:
            items[-1] += " " + line.strip()  # a list item written over several lines
    body = "".join(f"<li>{_inline(item)}</li>" for item in items)
    return f"<{tag}>{body}</{tag}>"


def render(text=None):
    """The guide as safe HTML."""
    text = PATH.read_text(encoding="utf-8") if text is None else text
    html = []
    for block in _blocks(text):
        first = block[0]
        if heading := _HEADING.fullmatch(first):
            level = len(heading[1]) + 1  # the page title is the only h1
            html.append(f"<h{level}>{_inline(heading[2])}</h{level}>")
        elif picture := _picture(first):
            html.append(picture)
        elif _BULLET.fullmatch(first):
            html.append(_list(block, _BULLET, "ul"))
        elif _NUMBERED.fullmatch(first):
            html.append(_list(block, _NUMBERED, "ol"))
        else:
            html.append(f"<p>{_inline(' '.join(line.strip() for line in block))}</p>")
    return mark_safe("\n".join(html))  # noqa: S308 — every piece is escaped above


def problems(text=None):
    """Writing this reader doesn't know, and pictures that don't exist: what the guide's test
    checks is empty."""
    text = PATH.read_text(encoding="utf-8") if text is None else text
    found = []
    for number, line in enumerate(text.splitlines(), start=1):
        for start, what in UNKNOWN:
            if line.startswith(start):
                found.append(f"line {number}: {what} is not shown in the app")
        if "![" in line and not _picture(line.rstrip()):
            found.append(f"line {number}: a picture must be on its own line, from {PICTURES}")
    for _, path in pictures(text):
        if not (PICTURE_DIR / path).is_file():
            found.append(f"picture {path} does not exist")
    leftover = re.sub(r"<[^>]+>", "", str(render(text)))
    for mark in ("**", "]("):
        if mark in leftover:
            found.append(f"{mark} is left in the page: unknown writing")
    return found
