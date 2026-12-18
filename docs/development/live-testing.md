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
tests pass only internal IDs so FESCO is not required. The stack must run
with auth checks enabled (`DISABLE_USER_AUTH_CHECK=false` and
`DISABLE_ADMIN_AUTH_CHECK=false`), as in CI.

Import tests upload the generated XLSX fixtures from `live-tests/data/`
(see that directory's README for the scenario matrix) with explicit
worksheet-name parameters, then assert routes, points, synonyms, warnings
and cleanup by fixture company. A Google Sheets import test runs only
when `LIVE_GSHEETS_URL` is set in the test environment (plus optional
`LIVE_SEA_WS`/`LIVE_RAIL_WS`/`LIVE_TRUCK_WS`/`LIVE_DROPP_WS`/
`LIVE_POINTS_WS`/`LIVE_SERVICES_WS`/`LIVE_SYNONYMS_WS` worksheet names);
the stack itself reads `GOOGLE_SERVICE_ACCOUNT_JSON` from its env.

## `live-tests/ui`

Standalone Node project using Playwright with TypeScript. It checks
functional user and admin scenarios through the real UI: calculator
results, demo link blurring with no edit controls, admin login, settings,
demo guests, point synonyms, cache invalidation and data import controls.
Screenshots are captured only on failure; the test results (traces,
videos and failure screenshots) are uploaded as the
`live-ui-artifacts` artifact.

### Environment

| Variable | Default | Purpose |
|---|---|---|
| `LIVE_BASE_URL` | `http://127.0.0.1:8090` | Base URL of the started stack |
| `ADMIN_LOGIN` | `admin` | Admin login used for UI authentication |
| `ADMIN_PASSWORD` | `admin` | Admin password used for UI authentication |
| `LIVE_CHROMIUM_PATH` | unset | System Chromium executable (Termux headless runs) |

### Running

```bash
cd live-tests/ui
npm install
npx playwright install chromium
npm test
```

On Termux there is no Playwright browser build: point
`LIVE_CHROMIUM_PATH` at the system Chromium and preload the platform
patch so Playwright accepts the host, e.g.
`DISPLAY=:0 NODE_OPTIONS="--require $HOME/android_patch.js" LIVE_CHROMIUM_PATH="$PREFIX/bin/chromium-browser" npx playwright test`
(headless runs do not need `DISPLAY`). Video recording is disabled in
that mode.

Tests seed their own unique data via the admin API and clean it up after
each test. Tests that create records through the UI remove them through
the UI in the same scenario.

