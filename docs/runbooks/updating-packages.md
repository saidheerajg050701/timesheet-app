# Updating packages

How the Python packages and the vendored front-end files are kept up to date without changing
how the app behaves ([D-187](../decisions/D-187-refactor-r4a-package-updates-pre-commit-and-ci.md)). About 20 minutes; nothing here
touches your databases or `.env`.

## When

- GitHub's **audit** check went red (a package got a known vulnerability), or
- every few months, as housekeeping.

## Python packages

```bash
cd ~/Documents/timesheet-app
make audit                      # ✅ "No known vulnerabilities found" (or a list of what to fix)
uv lock --upgrade --dry-run     # shows what would change; changes nothing
```
Read the list. Small steps of the same major version (5.2.18 → 5.2.20) are routine. For a
**new major version** of a package the app uses directly (the first number changes, e.g.
django-axes 8 → 9), read that package's change notes first and update it on its own.

```bash
uv lock --upgrade               # write the new versions into uv.lock
uv sync                         # install them
uv run playwright install chromium   # only if playwright is in the list: its new version needs its own browser
make check                      # ✅ "No changes detected": no package brought a migration
make test                       # ✅ "All checks passed."
make audit                      # ✅ again
```
- **"No changes detected" is not shown, or a package's notes say "run migrate":** stop. A
  migration changes the database; decide first, and [back up](backup-restore.md) before
  running `make migrate`.
- **`make test` stops at once with "The test browser is missing":** Playwright was updated
  and its browser was not downloaded yet (each Playwright version uses its own Chromium).
  Run `uv run playwright install chromium` (about a minute, nothing to do with the app or
  your data), then `make test` again. `make test` checks this before anything else.
- **A test fails:** go back to the versions that worked — `git restore uv.lock && uv sync` —
  and update without that package: `uv lock --upgrade --upgrade-package "<name><that-major>"`
  (for example `"django-axes<10"`). The app's code is not changed to fit an update.
- The app stays on **Django 5.2 LTS** (`django>=5.2,<5.3` in `pyproject.toml`) and
  **Python 3.13**; moving to a new Django or Python is a change of its own.

Then commit `uv.lock` (and `pyproject.toml` if it changed) and push; GitHub runs everything
again on a fresh machine.

## Vendored front-end files

Bootstrap, HTMX, Chart.js, the Inter font and the Lucide icons are saved in `static/vendor/`
(nothing is loaded from another site). The table in
[static/vendor/README.md](../../static/vendor/README.md) says which versions and where they
came from. They are replaced **only** for a security fix, or a fix for a bug that affects the
app — a feature release is not a reason, because a new version can change how pages look.

1. Compare the table with the library's latest release and read its release notes and
   security advisories.
2. If an update is needed: download the same files from the same source into the same paths,
   update the table, run `make test`, and look at the pages in light and dark, on a wide
   screen and a phone (`scripts/visual_review`).

## The Docker images

`Dockerfile`, `compose.yaml` and the PostgreSQL service in `.github/workflows/ci.yml` pin their
base images to an exact build (`name:tag@sha256:…`). To move one forward, look up the new
digest and replace it everywhere it appears (the PostgreSQL one is in two files):
```bash
docker buildx imagetools inspect python:3.13-slim --format '{{json .Manifest.Digest}}'
docker buildx imagetools inspect postgres:18-alpine --format '{{json .Manifest.Digest}}'
docker buildx imagetools inspect ghcr.io/astral-sh/uv:0.13.4 --format '{{json .Manifest.Digest}}'   # Dockerfile
docker buildx imagetools inspect axllent/mailpit --format '{{json .Manifest.Digest}}'              # compose.yaml
```
Then `docker compose build` and `docker compose run --rm tests`. Stay on Python 3.13; a new
PostgreSQL major version needs a plan for the existing volume (`pg_upgrade` or dump and
restore), so move it deliberately. After `uv lock --upgrade`, `docker compose up -d --build`
rebuilds the images with the new packages.

## The checks' own tools

`.pre-commit-config.yaml` and `.github/workflows/ci.yml` pin their tools to exact commits.
To move them to newer releases: `uv run pre-commit autoupdate --freeze`, then `make hooks-run`;
for the workflow, replace each `uses: …@<commit>  # vX.Y.Z` with the commit of the new release.
