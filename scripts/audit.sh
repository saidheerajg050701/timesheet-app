#!/usr/bin/env bash
# Known-vulnerability check of the Python packages (Refactor R4a, D-187): the exact versions
# in uv.lock against the Python Packaging Advisory Database, with pip-audit. Changes nothing;
# pip-audit runs in its own temporary environment and is not installed into the app.
# Usage: bash scripts/audit.sh   (or: make audit)
set -euo pipefail
cd "$(dirname "$0")/.."

locked="$(mktemp)"
trap 'rm -f "$locked"' EXIT
uv export --locked --format requirements-txt --no-emit-project --quiet --output-file "$locked"
uvx pip-audit==2.10.1 --requirement "$locked" --require-hashes --disable-pip
