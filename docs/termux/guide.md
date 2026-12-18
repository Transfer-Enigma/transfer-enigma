# Termux Port: Guide

Running Transfer Enigma natively on Termux (Android), without Docker.
Technical decisions and workarounds behind this setup are in
[`workarounds.md`](./workarounds.md). Everything is invoked from the
repository root via `termux/Makefile` (`make -C termux <target>`).

## Commands

| Task | Command |
|---|---|
| Install: pkgs + venv + frontends + runit services | `make -C termux install [ARGS=...]` |
| Dev group + lint tooling | `make -C termux install-dev` |
| (Re)install runit services | `make -C termux setup [ARGS=--autostart --dev]` |
| Bring the stack up / down | `make -C termux start [ARGS=--dev]` / `stop [ARGS=--all]` |
| Service states + port probe | `make -C termux status` |
| Alembic passthrough | `make -C termux migrate [ARGS=...]` |
| Build both frontends | `make -C termux build-front` |
| Pytest (native, SQLite in-memory) | `make -C termux test [ARGS=--stop-stack]` |
| Lint (isort + flake8; Termux equivalent of `lint-backend`) | `make -C termux lint` |

## First install

Requirements: Termux from F-Droid/GitHub (`pkg install` works), packages
`python`, `uv`, `nodejs-lts`+`npm`, `mariadb`, `nginx`, `redis`,
`python-pandas`, `git`, `clang`, `make`, `rust` (for `pydantic-core`),
`termux-services` with `runsvdir` running, and a root `.env` (from
`.env.example`; database passwords may be arbitrary).

```bash
make -C termux install            # == termux/scripts/install.sh (idempotent)
make -C termux install ARGS=--skip-frontends
make -C termux install-dev        # dev group: ipython, pre-commit, isort, flake8, ...
make -C termux start              # == termux/scripts/start.sh
make -C termux start ARGS=--dev   # dev mode: Vite servers behind nginx
make -C termux status
make -C termux stop
```

`install.sh` flags: `--skip-apt`, `--skip-python`, `--skip-frontends`. It
installs packages, creates the venv, installs Python requirements one by
one, builds both frontends, and lays out the runit services. It is safe
to re-run after `pkg upgrade` or a lockfile change.

The app is served at `http://127.0.0.1:8090/` (from a phone browser:
`http://<phone-ip>:8090/`; nginx listens on all interfaces by default).

Startup sequence (`start.sh` reproduces the compose `depends_on` order):
`mysqld`, `db-provision`, `redis`, `alembic upgrade head`, `initializer`,
(dev: frontends), backends, nginx. One-shot steps run from the script,
never under runit. Autostart after reboot:

```bash
termux/scripts/setup-services.sh --autostart          # prod
termux/scripts/setup-services.sh --autostart --dev    # dev
```

## Modes

| | prod | dev (`start ARGS=--dev`) |
|---|---|---|
| nginx | serves `Node/apps/*/dist` directly | proxies to Vite on 5173/3001 |
| services | redis, calculator, auth, backadmin, nginx | + frontend, adminfront |
| uvicorn | plain | `--reload` when `watchfiles` imports (it does not on Termux: see workarounds) |
| nginx config | `termux/nginx/nginx.conf` | `termux/nginx/nginx-dev.conf` |

Switch modes by stopping and starting with the other flag;
`render-nginx.sh` re-renders and reloads nginx. Check a config without
writing it: `termux/scripts/render-nginx.sh --dev --check`.

## Logs

- App logs: `termux/logs/*.log` (`LOG_DIR` from settings).
- Uvicorn tracebacks are **not** there: stderr goes through `svlogger` to
  `$PREFIX/var/log/sv/<svc>/current`. Grep that first on a bare
  `Internal Server Error`.

Day-to-day:

```bash
make -C termux status                    # service states + open ports
sv status calculator                     # one service
tail -f $PREFIX/var/log/sv/calculator/current
make -C termux test                      # pytest without Docker
make -C termux lint                      # isort + flake8 (lint-backend equivalent)
make -C termux migrate ARGS="current"    # any alembic call
sv disable calculator                    # autostart off, service keeps running
sv enable calculator
```

## Import on Termux (Google Sheets to DB to API)

Import is native (no Docker admin container): nginx `:8090` to
`/admin/api/` to backadmin `:8082`. Pipeline details:
[`../features/admin/data-import.md`](../features/admin/data-import.md).

CLI auth (credentials from the root `.env`; there is no `.env.cli`):

```bash
cd Python && set -a && . ../.env && set +a \
  && export ADMIN_USER="$ADMIN_LOGIN" ADMIN_PASSWORD \
     GSHEETS_URL="$DEFAULT_GSHEETS_URL" \
     GOOGLE_SERVICE_ACCOUNT_PATH="../resources/backend_admin/google_service_account.json" \
     AUTH_API_URL="http://127.0.0.1:8090/api/user" \
  && .venv/bin/python -m cli login        # token -> ~/.opencode-token
```

- Every API-hitting CLI command needs the port (`CLISettings` defaults to
  `localhost:80`, the Docker convention): pass
  `--api-url http://127.0.0.1:8090/api` for `route-query` or export
  `AUTH_API_URL` for `login`; `route-query` also requires
  `ADMIN_USER`/`ADMIN_PASSWORD` in the environment.
- JWT expires in minutes: after a pause, `401 Signature has expired`
  means re-run `login`.
- Import: `curl -X POST http://127.0.0.1:8090/admin/api/data/update-from-gsheets -H "Cookie: access_token_cookie=$(cat ~/.opencode-token)"`
  returns `200 {routesCount, routesInsertedCount, warnings}`. It is
  idempotent (merge on the fingerprint unique key): `routesCount` is the
  raw sheet row count, `routesInsertedCount` what survived the filters.
- Code changes need `sv restart backadmin` (no `--reload` on Termux).
- `route-query --weight` is in **tonnes** (matched against
  `containers.weight_from/weight_to`): `--weight 20`, not `20000`.
- Known accepted warnings: rows with enum values outside the schema are
  skipped with a warning, as are rows with unknown points or no price.

## Layout

```
termux/
├── Makefile            # make -C termux <target> [ARGS=...]
├── .env.termux         # overrides on top of root .env (committed)
├── nginx/              # nginx.conf (prod), nginx-dev.conf (dev)
├── scripts/
│   ├── lib.sh          # paths, export_shell_env, runit helpers
│   ├── install.sh      # packages + venv + frontends + services
│   ├── install-dev.sh  # dev group, one by one with exclusions
│   ├── lint.sh         # isort + flake8 from the venv
│   ├── setup-services.sh   # layout services into $PREFIX/var/service
│   ├── render-nginx.sh     # @VAR@ render + nginx -t + reload
│   ├── run-uvicorn.sh  # shared uvicorn launcher (127.0.0.1)
│   ├── db-provision.sh # CREATE DATABASE/USER/GRANT from .env
│   ├── migrate.sh      # alembic upgrade head
│   ├── build-front.sh  # npm ci + build (with sass repair)
│   ├── test.sh         # native pytest (warns if the stack is up)
│   ├── start.sh / stop.sh / status.sh
│   └── cron-based markers (.runtime-mode: dev|prod, written by start.sh)
├── mysql/termux-memory.cnf   # MariaDB memory budget for the device
├── sv/*/run            # runit service definitions (symlinked into $PREFIX)
└── logs/               # backend LOG_DIR (gitignored)
```

Runtime artifacts stay outside the repo: redis data in
`$PREFIX/var/lib/termux-redis` (keep only the tracked `.gitkeep` in
`config/redis/data/`; delete stray `dump.rdb`/`appendonlydir`), runit
logs in `$PREFIX/var/log/sv/`. The admin frontend `dist/` stays untracked
on purpose.
