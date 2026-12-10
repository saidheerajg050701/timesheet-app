# D-196: Refactor R4c – the first day in Docker says what to do

- **Status:** Accepted
- **Area:** Tooling
- **From:** Refactor R4c – pre-handover fixes from the readiness review, Part B (commit pending)
- **Recorded:** 2026-12-10

## Context

The readiness review followed README quick start A as a newcomer would and met three things
that explain themselves badly: `docker compose exec web python tasks.py lint` (also `test`,
`test-fast`, `e2e`) ended in "No module named ruff / pytest" although the docs said every task
runs there; with the two example lines of `docker.env` unchanged, `docker compose up` said
"Started" while the web container had stopped; and the links in emails used
`http://localhost:8000` while every doc said `http://127.0.0.1:8000`, so a link landed where
the reader was not logged in.

## Decision

**The web image stays small** (the app only, [D-189](D-189-refactor-r4b-docker-for-local-development.md)). In `tasks.py`, the tasks that need a
test tool check for it first (`needs`): without it `lint`, `test`, `test-fast` and `e2e` stop
with one line naming `docker compose run --rm tests python tasks.py <task>`, and `hooks` /
`hooks-run` say to run them outside Docker (they need the Git folder). The docs name the tests
container for those tasks.

**`docker-start` reads the two example values** from `docker.env.example` (never from a
private file) and compares them with what the container was given. An unchanged value is named
in the first line of `docker compose logs web`, with what to do; for the secret key it stops
there (the app would refuse to start anyway, [D-145](D-145-the-secret-key-can-t-stay-the.md)), for the demo password it goes on
(only `demo` needs it, [D-146](D-146-seed-demo-refuses-the-example-demo-password.md)). README quick start A checks with `docker compose ps`.

**One address:** `SITE_URL` in `docker.env.example` and every doc say `http://127.0.0.1:8000`
(inbox: `http://127.0.0.1:8025`). The messages of the first-run checks name `docker.env` as
well as `.env`, and "start over" points to the demo-data runbook.

## Consequences

- **Checked by:** [T-374](../testing.md#t-374), [T-354](../testing.md#t-354)
- **Cited in code:** [`tasks.py`](../../tasks.py)
- **Related decisions:** [D-189](D-189-refactor-r4b-docker-for-local-development.md), [D-190](D-190-refactor-r4b-any-os-task-runner.md), [D-145](D-145-the-secret-key-can-t-stay-the.md), [D-146](D-146-seed-demo-refuses-the-example-demo-password.md)
