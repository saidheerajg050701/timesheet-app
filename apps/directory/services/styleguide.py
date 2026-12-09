"""What the style guide page shows (Change 14, D-176): read from the real files, so the page
can never drift from the design system — the tokens in static/css/tokens.css, the icons in
the vendored Lucide sprite, and the status tones of the badge component (D-102)."""

import re
from pathlib import Path

from django.conf import settings

from apps.timesheets.templatetags.timesheet_tags import BUDGET_TONES, TONES, status_label

STATIC = Path(settings.BASE_DIR) / "static"
COLOUR_GROUPS = (
    ("Brand", ("--ts-brand-",)),
    ("Accent and links", ("--ts-accent", "--ts-on-accent", "--ts-link")),
    ("Text", ("--ts-text", "--ts-code")),
    ("Surfaces and borders", ("--ts-bg", "--ts-surface", "--ts-border", "--ts-backdrop")),
    ("Meaning", ("--ts-success", "--ts-danger", "--ts-warning", "--ts-info")),
    ("Charts", ("--ts-chart-",)),
)
TYPE_SIZES = ("3xl", "2xl", "xl", "lg", "base", "md", "sm", "xs", "2xs")
SPACES = ("1", "2", "3", "4", "5", "6", "7")
RADII = ("sm", "", "lg", "pill")
SHADOWS = ("sm", "", "lg")
MOTION = ("fast", "base", "slow")  # --ts-motion-*: how long things move (D-180)


def light_tokens():
    """{name: value} of the light block of tokens.css, in file order."""
    css = (STATIC / "css" / "tokens.css").read_text()
    light = css[css.index(":root") : css.index('[data-bs-theme="dark"] {')]
    return dict(re.findall(r"(--ts-[\w-]+):\s*([^;]+);", light))


def colour_groups():
    names = [n for n in light_tokens() if not n.endswith("-rgb")]
    return [
        (title, [n for n in names if n.startswith(prefixes)]) for title, prefixes in COLOUR_GROUPS
    ]


def icon_names():
    sprite = (STATIC / "vendor" / "lucide" / "sprite.svg").read_text()
    return re.findall(r'<symbol id="i-([\w-]+)"', sprite)


def statuses():
    """[(tone, [(code, label), …])]: every status and flag, grouped by its badge tone."""
    by_tone = {}
    for code, tone in TONES.items():
        by_tone.setdefault(tone, []).append((code, status_label(code)))
    for label, tone in BUDGET_TONES.items():
        by_tone.setdefault(tone, []).append((label, label))
    return sorted(by_tone.items())


def context():
    return {
        "colour_groups": colour_groups(),
        "tones": sorted({*TONES.values()}),
        "statuses": statuses(),
        "icons": icon_names(),
        "type_sizes": TYPE_SIZES,
        "spaces": SPACES,
        "radii": RADII,
        "shadows": SHADOWS,
        "motion": MOTION,
    }
