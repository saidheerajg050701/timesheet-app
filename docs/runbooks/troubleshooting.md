# Troubleshooting

## Running the app

| Problem | Fix |
|---|---|
| "That port is already in use" / port 8000 busy | Another copy is still running: stop it with Control + C in its Terminal. Or `lsof -i :8000`, then `kill <PID>`. Or use another port: `uv run python manage.py runserver 8001` and open http://127.0.0.1:8001 |
| "DJANGO_SECRET_KEY is still the example value" or "…is only N characters" | Make a key with `uv run python -c "import secrets; print(secrets.token_urlsafe(50))"` and paste it into `.env` as `DJANGO_SECRET_KEY`. With `DJANGO_DEBUG=False` the app won't start until you do ([D-145](../decisions/D-145-the-secret-key-can-t-stay-the.md)) |
| `PAY_PERIOD_ANCHOR` error at start | It must be a Sunday, e.g. `2026-01-04` ([D-113](../decisions/D-113-pay-periods.md)) |
| `no such table` | Run both migrations: `make migrate` (or the two `migrate` commands) |
| `ModuleNotFoundError` | Use `uv run python …` (not plain `python`), or run `uv sync` |
| `uv: command not found` | `brew install uv`, then open a new Terminal |
| `notifications.E001` at start ("EMAIL_HOST … is not this Mac") | Email may go only to this Mac: set `EMAIL_HOST=localhost` (Mailpit) or `EMAIL_BACKEND=django.core.mail.backends.console.EmailBackend` in `.env`. More: [email testing](email-testing.md#if-something-is-wrong) |
| Wrong Python version | `uv python install 3.13`, then `uv sync` |
| A plain "Something went wrong" page | `DJANGO_DEBUG=False` hides details on purpose ([D-96](../decisions/D-096-debug-off-for-daily-use.md)). The error and its traceback are in the Terminal running `runserver` (in Docker: `docker compose logs web`) — without any data that was sent ([D-195](../decisions/D-195-refactor-r4c-server-errors-are-logged-without-data.md)); `DJANGO_DEBUG=True` shows more while investigating, never on a server |
| A page looks wrong right after an update | Reload it once with ⌘⇧R |
| Terminal shows `dquote>` or `quote>` | A pasted command was split. Press Control + C and copy it again |

## Logging in

| Problem | Fix |
|---|---|
| "Login locked" after wrong passwords | Wait 15 minutes, use "Forgot your password?", or ask HR (Admin → the employee → **Clear lockout**) |
| Many people are locked at once | Behind a proxy `TRUSTED_PROXY_COUNT` isn't set, so everyone seems to have one address (the console says so once). Set it, restart, and clear the records in Admin → Access attempts |
| "You were logged out after 30 minutes without activity" | On purpose ([D-200](../decisions/D-200-change-16-a-login-ends-by-itself.md)); `SESSION_IDLE_MINUTES` in `.env` changes the time |
| Forgot the demo password | It is the `DEMO_PASSWORD` line in your `.env` |
| Can't sign up | Sign-up needs an invitation from HR; an old link says "no longer works": HR sends a new one |
| "Email is off, and an invitation is an email" | Set `NOTIFICATIONS_ENABLED=True` and where mail goes: [email testing](email-testing.md) |

## Data

| Problem | Fix |
|---|---|
| `seed_demo` says the database already has data | It never overwrites. To start over, move the databases aside: [demo data → Start over](demo-data.md#start-over-with-fresh-demo-data) |
| "DEMO_PASSWORD is still the example value" | Put a password of your own (12+ characters) in `.env`, then run `seed_demo` again |
| Payroll says "out of sync", or is empty after approving | `uv run python manage.py sync_payroll` (safe to repeat) |
| Exported payroll before registers existed and see no registers | `uv run python manage.py build_registers` once ([payroll run](payroll-run.md#registers-for-older-exports)) |
| "Task not recorded" on older project work | Weeks saved before tasks existed; choose a task for that row (⋮ → Change row) when the week is saved again |
| Deadline looks an hour off | Check `COMPANY_TZ` in `.env`; the daylight-saving tests (T-15) check the rule |
| Project budget shows "Rate missing" | That person has no pay record for those days: HR adds one in Admin → the employee → Pay |

## Tests and development

| Problem | Fix |
|---|---|
| Anything about Docker (ports, `docker.env`, the inbox) | [Docker runbook → If something goes wrong](docker.md#if-something-goes-wrong) |
| `make test` stops with "The test browser is missing" (or browser tests say "Executable doesn't exist") | `uv run playwright install chromium` — once, and again after a Playwright update — or `bash scripts/test_all.sh --browser-channel chrome` |
| Git shows the wrong author | `git config --show-origin user.name`; also check your home folder isn't a Git repository ([setup](setup.md#to-change-the-app-developers)) |
| Claude Code uses API billing | Remove `ANTHROPIC_API_KEY` from `~/.zshrc`, open a new Terminal |
| `claude: command not found` | Open a new Terminal or `source ~/.zshrc` |
| "code: command not found" from Claude Code in Antigravity | Harmless if you installed the extension by hand |
| Hit the Claude usage limit | Wait for the reset, then continue the same change |
