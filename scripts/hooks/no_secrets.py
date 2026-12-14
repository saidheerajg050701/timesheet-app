#!/usr/bin/env python3
"""Pre-commit guard (Refactor R4a, D-187): refuse a commit that contains something that looks
like a real secret key, password or token.

    python scripts/hooks/no_secrets.py FILE [FILE ...]     # exit 1 and a list when it finds one

It looks for a secret-sounding name (…SECRET_KEY, …PASSWORD, …TOKEN, API_KEY, …) that is given
a written-out value of 12 or more characters, as in `.env` (NAME=value) or in code
(name = "value", "name": "value"). It never prints the value. Standard library only.

The fake values the project uses on purpose are listed below (the placeholders of .env.example,
the screenshot tool's password, the examples in the docs); tests/ is not scanned, because the
tests log in with made-up passwords on throwaway databases. A new fake value is added to
ALLOWED_VALUES; a real secret belongs in .env, which is never committed. It is a net with
holes, not a proof: it catches the usual accident (a key or password pasted next to its name).
"""

import re
import sys
from pathlib import Path

WORDS = r"secret[_-]?key|password|passwd|pwd|token|api[_-]?key|private[_-]?key"
NAME = rf"[A-Za-z0-9_.-]*(?:{WORDS})[A-Za-z0-9_-]*"
# name = "value" / name: "value" / "name": "value" (code, JSON, YAML) — a quoted literal
QUOTED = re.compile(rf"""(?ix) ["']? \b({NAME}) ["']? \s* [:=] \s* (["']) ([^"'\s]{{12,}}) \2""")
# NAME=value at the start of a line (.env files, shell)
BARE = re.compile(rf"""(?ix) ^ \s* (?:export \s+)? ({NAME}) = ([^\s"'#]{{12,}}) \s* (?:\#.*)? $""")

# Fake values that are in the repository on purpose. They unlock nothing real.
ALLOWED_VALUES = {
    "change-me-to-a-long-random-string",  # .env.example's DJANGO_SECRET_KEY (refused by the app)
    "choose-a-strong-demo-password",  # .env.example's DEMO_PASSWORD (refused by seed_demo)
    "Visual-Review-Pass-2026",  # scripts/visual_review: the screenshot tool's test accounts
    "Correct-Horse-42!",  # docs/testing.md: the example tests
    "Same-Password-123",
    "local-development-only",  # docker.env.example: the local PostgreSQL container (D-189)
    "local-development-only-admin",  # … its administrator
    "local-development-only-payroll",  # … and the payroll database's own login (D-205)
    "local-development-only-owner",  # … the owner and app logins of each database (D-208)
    "local-development-only-app",
    "local-development-only-payroll-owner",
    "local-development-only-payroll-app",
}
# The tests log in with made-up passwords on throwaway test databases: not scanned.
SKIPPED_FOLDERS = ("tests/",)
# Not a written-out secret: a template tag, a function call, a path, a sentence fragment.
NOT_A_VALUE = re.compile(r"[{}()<>\[\]$%]|^https?://|^\.{0,2}/")
SKIPPED_SUFFIXES = {".png", ".jpg", ".ico", ".woff2", ".svg", ".lock", ".min.js", ".min.css"}


def looks_real(value):
    if value in ALLOWED_VALUES or NOT_A_VALUE.search(value):
        return False
    return len(set(value)) >= 6  # "xxxxxxxxxxxx" and "************" are placeholders


def problems(path):
    """[(line number, name)] of the lines in `path` that look like a real secret."""
    file = Path(path)
    if file.as_posix().startswith(SKIPPED_FOLDERS) or not file.is_file():
        return []
    if file.name.endswith(tuple(SKIPPED_SUFFIXES)):
        return []
    try:
        text = file.read_text(encoding="utf-8")
    except (UnicodeDecodeError, OSError):
        return []  # not text: nothing to read
    found = []
    for number, line in enumerate(text.splitlines(), start=1):
        if "no-secrets: allow" in line:  # an explained exception, written on that line
            continue
        hits = [(m.group(1), m.group(3)) for m in QUOTED.finditer(line)]
        bare = BARE.match(line)
        if bare:
            hits.append((bare.group(1), bare.group(2)))
        found.extend((number, name) for name, value in hits if looks_real(value))
    return found


def main(paths):
    bad = [(path, number, name) for path in paths for number, name in problems(path)]
    for path, number, name in bad:
        print(f"{path}:{number}: {name} is given a value that looks like a real secret.")
    if bad:
        print(
            "\nNothing was committed. A real key or password belongs in .env (never committed)."
            "\nIf this is a fake value for tests, add it to ALLOWED_VALUES in"
            " scripts/hooks/no_secrets.py."
        )
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
