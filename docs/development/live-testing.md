# Live Testing

Live tests exercise a fully started Transfer Enigma stack through nginx. They
are independent of the unit tests in `Python/tests/` (which stay part of
`make test`). Each stage lives in its own directory under `live-tests/` and
has its own environment and dependencies.

## Structure

```text
live-tests/
  api/       # Python (pytest + httpx), requirements.txt
  ui/        # Node + npm, Playwright TypeScript, functional UI checks
  quality/   # Node + npm, Playwright TypeScript + visual report gate
```

## `live-tests/api`

Standalone Python project that talks only over HTTP to the nginx entrypoint.

### Environment

| Variable | Default | Purpose |
|---|---|---|
| `LIVE_BASE_URL` | `http://127.0.0.1:8090` | Base URL of the started stack |
| `ADMIN_LOGIN` | `admin` | Admin login used for API authentication |
| `ADMIN_PASSWORD` | `admin` | Admin password used for API authentication |

### Running

```bash
cd live-tests/api
python -m venv .venv
. .venv/bin/activate
pip install -r requirements.txt
pytest
```

### Test data

The suite creates a unique test dataset via the admin CRUD API (company,
points, container, service, route segment, drop-off, demo guest, synonym)
and removes it in reverse dependency order after the run. Route calculation
tests pass only internal IDs so FESCO is not required. The import endpoint
is checked only for authentication rejection because its default fields
config is a local, untracked resource; import uploads are covered by unit
tests.

## `live-tests/ui`

Standalone Node project using Playwright with TypeScript. It checks
functional user and admin scenarios through the real UI: calculator
results, demo link blurring with no edit controls, admin login, settings,
demo guests, point synonyms, cache invalidation and data import controls.
Screenshots are not captured here; artifacts are traces, videos and
screenshots on failure only.

### Environment

| Variable | Default | Purpose |
|---|---|---|
| `LIVE_BASE_URL` | `http://127.0.0.1:8090` | Base URL of the started stack |
| `ADMIN_LOGIN` | `admin` | Admin login used for UI authentication |
| `ADMIN_PASSWORD` | `admin` | Admin password used for UI authentication |

### Running

```bash
cd live-tests/ui
npm install
npx playwright install chromium
npm test
```

Tests seed their own unique data via the admin API and clean it up after
each test. Tests that create records through the UI remove them through
the UI in the same scenario.

## `live-tests/quality`

Standalone Node project using Playwright with TypeScript. It independently
navigates the admin, user and demo pages, captures a screenshot for every
step into `report/screenshots/` and assesses each screenshot with a free
OpenCode vision model invoked through the OpenCode CLI (no auth required).
Results are written to `report/report.csv`.

### Report format

`report/report.csv` has the columns
`step,screenshot,result,comment`. `screenshot` is relative to `report/`.
`result` is strictly one of `GOOD`, `NORMAL`, `WARNING`, `ERROR`,
`CRITICAL`; `comment` is optional.

The quality gate is blocking only when the report contains `ERROR` or
`CRITICAL` rows. A visual judge failure (CLI missing, timeout, unparsable
answer) is recorded as `WARNING` with an explanatory comment and does not
block by itself; functional step failures are recorded as `ERROR`.

### Environment

| Variable | Default | Purpose |
|---|---|---|
| `LIVE_BASE_URL` | `http://127.0.0.1:8090` | Base URL of the started stack |
| `ADMIN_LOGIN` | `admin` | Admin login used for UI authentication |
| `ADMIN_PASSWORD` | `admin` | Admin password used for UI authentication |
| `LIVE_VISUAL_MODEL` | `opencode/nemotron-3.5-super-vl-free` | Free OpenCode vision model for screenshot assessment |
| `OPENCODE_BIN` | `opencode` | Path to the OpenCode CLI binary |

### Running

```bash
cd live-tests/quality
npm install
npx playwright install chromium
npm test
```

The OpenCode CLI must be installed and available in `PATH`. The report is
regenerated on every run under `report/` (git-ignored).

## CI

`.github/workflows/project-live-tests.yml` runs all three stages in one job
for pull requests that are not drafts (and on manual dispatch). Draft pull
requests skip the job. The workflow builds the stack images tagged
`latest-stable`, prepares a `.env` and self-signed nginx certificates, runs
migrations, starts the stack and waits for `http://127.0.0.1:8090/` and the
API entrypoints.

The API, UI and quality stages run independently, so a failure in one stage
does not stop the remaining stages. The quality `report/` directory
(`report.csv` plus `screenshots/`) is uploaded as the
`live-quality-report` artifact with `if: always()`. The job fails if any of
the three stages fails; the quality stage itself is blocking only on
`ERROR`/`CRITICAL` rows in its report. In CI the OpenCode CLI is installed
with `npm install -g opencode-ai`; the default free vision model needs no
auth.
