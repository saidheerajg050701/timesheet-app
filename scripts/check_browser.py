"""Is the browser for the browser tests there? Run first by scripts/test_all.sh and `make e2e`,
so a missing browser is one clear line at the start instead of an error in every browser test.

Playwright uses its own Chromium, downloaded once per Playwright version: after a Playwright
update (docs/runbooks/updating-packages.md) the old download no longer fits. The check starts
the browser the tests would use and closes it again; it opens no page.

Usage: uv run python scripts/check_browser.py [the e2e step's pytest arguments]
"""

import sys

INSTALL = "uv run playwright install chromium"
MISSING = (
    "The test browser is missing (it is downloaded once, and again after a Playwright "
    f"update). Run this, then run the tests again:  {INSTALL}"
)
NO_CHANNEL = (
    "The browser asked for with --browser-channel ({channel}) is not installed on this "
    f"computer. Install it, or leave --browser-channel out after running:  {INSTALL}"
)

NOT_THERE = ("playwright install", "Executable doesn't exist", "is not found")  # Playwright's words


def channel_from(args):
    """ "chrome" from [... "--browser-channel", "chrome"] or ["--browser-channel=chrome"]."""
    for position, arg in enumerate(args):
        if arg == "--browser-channel" and position + 1 < len(args):
            return args[position + 1]
        if arg.startswith("--browser-channel="):
            return arg.split("=", 1)[1]
    return None


def start_and_close(channel):
    from playwright.sync_api import sync_playwright

    with sync_playwright() as playwright:
        playwright.chromium.launch(channel=channel).close()


def problem(args, start=None):
    """The one line to show when the tests' browser can't start, or "" when it can."""
    channel = channel_from(args)
    try:
        (start or start_and_close)(channel)
    except Exception as error:  # Playwright's own error, or anything else that stops the start
        text = str(error)
        if any(sign in text for sign in NOT_THERE):
            return NO_CHANNEL.format(channel=channel) if channel else MISSING
        first_line = text.strip().splitlines()[0] if text.strip() else type(error).__name__
        return f"The test browser could not start: {first_line}"
    return ""


def main(args):
    found = problem(args)
    if found:
        print(f"\n✗ {found}\n", file=sys.stderr)
        return 1
    print("The test browser is installed.")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
