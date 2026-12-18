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
