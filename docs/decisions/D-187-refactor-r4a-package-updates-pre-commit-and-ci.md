# D-187: Refactor R4a – package updates, pre-commit guard and GitHub Actions CI

- **Status:** Accepted
- **Area:** Tooling
- **From:** Refactor R4a – Package updates, pre-commit checks, GitHub Actions CI (`68d2cef`)
- **Recorded:** 2026-12-08

## Context

After Change 15 the app's packages had not been updated since they were first installed,
only `.gitignore` stood between a private file and a public repository, and the tests ran
only on the owner's Mac. R4a adds the three safety rails without changing how the app looks
or behaves ([D-01](D-001-test-all-sh.md) stays the one test script).

## Decision

**Updating packages.** Python packages are updated in `uv.lock` to the newest versions that
fit `pyproject.toml`; the app stays on **Django 5.2 LTS** (`django>=5.2,<5.3`) and
**Python 3.13**. The order is always: the vulnerability check, update, the whole test script,
the vulnerability check again. A major version of a package is taken on its own, and only when
it brings no migration and no difference in a setting or behaviour the app uses; otherwise the
older version stays — app code is never changed to fit an update. **An update that brings a
migration stops the work until the owner decides.** Vendored front-end files (Bootstrap, HTMX,
Chart.js, Inter, Lucide) are replaced only for a security fix or a fix for a bug that affects
the app; a feature release is not a reason. The runbook is
[updating packages](../runbooks/updating-packages.md).

**Known vulnerabilities.** `scripts/audit.sh` (`make audit`) checks the exact locked versions
with `pip-audit`, which runs in its own temporary environment and is not a dependency of the
app.

**Pre-commit guard.** `.pre-commit-config.yaml`, turned on once per copy of the repository
with `make hooks`; `pre-commit` is a development-only package.
- **Private files:** a commit that contains `.env` (any `.env…` except `.env.example`), a
  `*.sqlite3` database or anything under `backups/` is refused, even when it was forced past
  `.gitignore`.
- **Secrets:** `scripts/hooks/no_secrets.py` refuses a secret-sounding name
  (`DJANGO_SECRET_KEY`, `…PASSWORD`, `…TOKEN`, `API_KEY` …) given a real-looking value; it
  never prints the value; the project's known fake values are listed in it, and `tests/` is not
  scanned. `gitleaks` adds its standard rules for the keys of well-known services, and private
  key files are refused. These are nets with holes, not proofs: the rule stays that a real
  secret lives only in `.env`.
- **Hygiene:** Ruff lint and Ruff format (the project's own locked Ruff), merge-conflict
  markers, files over 500 KB, trailing whitespace, a final newline, valid YAML and TOML.

**GitHub Actions.** `.github/workflows/ci.yml` runs on every push and pull request: the locked
packages, the pre-commit checks on every file, a secrets scan of the whole history, and
`bash scripts/test_all.sh` — the same script as on the owner's Mac, with Chromium for the
browser tests. A second job runs the vulnerability check, also every Monday.
- **No secrets:** there is no `.env`; tests use `config.settings.test`, in-memory test
  databases and made-up passwords; the Django secret key is random, masked, and lives for one
  run. The workflow reads no stored secret.
- **Nothing leaks:** read-only permission, no artifact is uploaded, the environment is never
  printed, no demo data is seeded, and it never runs on `pull_request_target`.
- **Pinned:** every action and every third-party hook is pinned to an exact commit.
- **Test browser checked first (added after `68d2cef`):** a Playwright update needs its own
  new Chromium (`uv run playwright install chromium`). `scripts/test_all.sh` and `make e2e`
  start with `scripts/check_browser.py`, which stops with one line naming that command when
  the browser the tests would use can't start.

## Consequences

- **Checked by:** [T-338](../testing.md#t-338), [T-339](../testing.md#t-339), [T-340](../testing.md#t-340), [T-341](../testing.md#t-341)
- **Cited in code:** [`.pre-commit-config.yaml`](../../.pre-commit-config.yaml), [`.github/workflows/ci.yml`](../../.github/workflows/ci.yml), [`scripts/hooks/no_secrets.py`](../../scripts/hooks/no_secrets.py), [`scripts/audit.sh`](../../scripts/audit.sh), [`scripts/check_browser.py`](../../scripts/check_browser.py), [`.gitleaks.toml`](../../.gitleaks.toml), [`Makefile`](../../Makefile)
- **Related decisions:** [D-01](D-001-test-all-sh.md), [D-145](D-145-the-secret-key-can-t-stay-the.md)
