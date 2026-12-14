# The app as a container image (Refactor R4b, D-189). Two images come out of this file:
#
#   app   (the default)  the app and PostgreSQL's backup tools: what `docker compose up` runs
#   test                 the app plus the test tools and the test browser: `docker compose run --rm tests`
#
# Nothing secret is in either image: no .env, no database, no password (.dockerignore keeps them
# out of the build; settings arrive as environment variables when a container starts). Packages
# are installed exactly as locked in uv.lock. The app runs as an ordinary user, not root.
#
# Base images are pinned to an exact build (@sha256:…), so the same file always builds the same
# image; docs/runbooks/updating-packages.md says how to move them forward.

FROM python:3.13-slim@sha256:168d3a5d10f2152f8e8d77b6843ac82c22a846cfefeef7afdf9aa630404e82a7 AS base

# uv, the installer the project uses everywhere (the same version as GitHub Actions).
COPY --from=ghcr.io/astral-sh/uv:0.13.4@sha256:9f130421e930bfbdc563c00740466603f8723158e90297d07957c2294640262b /uv /usr/local/bin/uv

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    UV_PROJECT_ENVIRONMENT=/opt/venv \
    UV_PYTHON_DOWNLOADS=never \
    UV_LINK_MODE=copy \
    UV_NO_CACHE=1 \
    PATH=/opt/venv/bin:$PATH

# An ordinary user for the app (no password, no login shell needed).
RUN useradd --create-home --uid 1000 app
WORKDIR /app

# PostgreSQL 18's own tools (pg_dump, pg_restore, psql) from PostgreSQL's apt repository, for
# backups and restores in both images (D-209; a copy used with Docker only runs them in a
# one-off app container, D-222): Debian's own are one version older than the server.
RUN apt-get update \
    && apt-get install --yes --no-install-recommends postgresql-common \
    && /usr/share/postgresql-common/pgdg/apt.postgresql.org.sh -y \
    && apt-get install --yes --no-install-recommends postgresql-client-18 \
    && rm -rf /var/lib/apt/lists/*

# The packages first, on their own: this step is reused until pyproject.toml or uv.lock change.
COPY pyproject.toml uv.lock .python-version ./
RUN uv sync --locked --no-dev --no-install-project


# --- the app -------------------------------------------------------------------------------
FROM base AS app
COPY --chown=app:app . .
USER app
EXPOSE 8000
# Migrates both databases, then starts the app (Django's own server: a production web server
# is the team's decision, docs/handover.md).
CMD ["python", "tasks.py", "docker-start"]


# --- the app with its test tools --------------------------------------------------------------
FROM base AS test
ENV PLAYWRIGHT_BROWSERS_PATH=/opt/playwright
# The development packages (pytest, Ruff, Playwright …) and Chromium with the system libraries
# it needs (libatomic1 first: Playwright's own installer needs it on this slim image). PostgreSQL's
# tools come from the base above.
RUN apt-get update \
    && apt-get install --yes --no-install-recommends libatomic1 \
    && uv sync --locked --no-install-project \
    && playwright install --with-deps chromium \
    && rm -rf /var/lib/apt/lists/* \
    && chmod -R a+rX /opt/playwright
COPY --chown=app:app . .
RUN chown app:app /app
USER app
CMD ["python", "tasks.py", "test"]
