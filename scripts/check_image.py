"""Run inside the app's Docker image (GitHub does, and T-353 reads it): nothing private may be
in it (Refactor R4b, D-189). Settings reach a container as environment variables, and the
containers use PostgreSQL, so none of these files has any business there.

    docker run --rm timesheet-app:local python scripts/check_image.py
"""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PRIVATE = (".env", ".env.*", "*.env", "*.sqlite3", "*.sqlite3-*", "backups", ".git")
ALLOWED = {".env.example"}


def private_files(root=ROOT):
    found = {path for pattern in PRIVATE for path in root.glob(pattern)}
    return sorted(path.name for path in found if path.name not in ALLOWED)


def main():
    found = private_files()
    if found:
        print("Private files in the image:", ", ".join(found), file=sys.stderr)
        return 1
    print("No private file in the image.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
