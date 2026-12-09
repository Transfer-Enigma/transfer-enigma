# termux/AGENTS.md — Termux (Android) Port Cache

Persistent memory for the Termux port: how to work with the system here.
**Update this file after every completed step of port work** (commit, config
change, dependency update, new file) — the root `AGENTS.md` carries only a
one-line pointer to this file, so anything not recorded here does not exist
for future sessions. Commit prefixes: `Termux:` (or `Nginx:`/`Python:`/`Docs:`
when the change is strictly that module; the shared generator/launcher uses
`Stack:`/`Scripts:` — see the root `AGENTS.md`). Narrative guide: [`termux/README.md`](./README.md).

---

## Scope rule (branch policy)

Port code lives **inside `termux/`**, docs included. The old "nothing outside
`termux/`" isolation of `feature/termux-support` no longer applies: the
stack-generator work (commits `Stack:`/`Scripts:`) made the root Makefile dispatch
to this port and added the shared config generator. Root files it owns:

| Root file | Role |
|---|---|
| `Makefile` | platform dispatch — `PLATFORM=desktop\|termux\|auto` (auto via `uname`); on Android every target runs `termux/scripts/*` |
| `.gitignore` | ignores `/generated/` and `/docker-compose.generated*.yml` |
| root `AGENTS.md` | commit prefixes (`Stack:`, `Scripts:`), the Makefile table, one pointer line to this file |
| `tools/stackgen/` | `@VAR@` config generator; `make stack-check` byte-compares templates with the reference files |
| `scripts/stack-up.sh` | desktop launcher: render the config, then `docker compose up` |

Rules still in force:
- port-only fixes (scripts, runit, nginx, this file + `termux/README.md`) never
  touch Python/Node/config — that still needs a decision recorded here;
- the two logger exceptions remain: `Python/apps/shared/logger.py` +
  `Python/apps/shared/config.py` (commit `Python: Make logger path configurable`,
  `LOG_DIR` env-driven, default `/var/log/app` unchanged);
- documentation for the port lives **only** in `termux/README.md` + this file —
  never create files in `docs/` for the port;
- runtime artifacts stay inside `termux/` or outside the repo: app logs →
  `termux/logs/` (`Settings.LOG_DIR`, exported by `export_shell_env()`), redis data →
  `$PREFIX/var/lib/termux-redis`, runit logs → `$PREFIX/var/log/sv/`. `config/redis/data/`
  keeps only the tracked `.gitkeep` — delete stray `dump.rdb`/`appendonlydir` left by
  an old redis run;
- admin `dist/` is **left untracked on purpose** (do not add `/dist` to its `.gitignore`);
- `PLAN.md` in the repository root is stale untracked junk — do not touch it.

**Verification after any restructuring:**
```bash
git status --short      # -> no unexpected files (dist/PLAN/resources excepted)
make stack-check        # -> templates still match the reference files
```

---

## How to run it

Docker does not run on Android; `termux/` re-implements the compose stack with
**runit** (`termux-services`) + the packaged nginx. Equivalence: nginx on **`:8090`**
(no root ⇒ no ports < 1024), backends on `127.0.0.1:8080/8081/8082`, redis (substitute
for the gone `valkey` package), MariaDB; one-shots (`db-provision`/`migrate`/`initializer`)
are executed by `termux/scripts/start.sh`, never under runit (runsv would restart them
forever).

Everything is run from the repository root through the **root `Makefile`**, which
detects the platform (`uname` → `PLATFORM=termux|desktop`, default `auto`) and on
Android dispatches to `termux/scripts/*`; pass `PLATFORM=desktop` to force the
docker path or `PLATFORM=termux` to force these scripts:

| Task | Command |
|---|---|
| install: pkgs + venv + frontends + runit services | `make install [ARGS=...]` |
| dev group + lint tooling | `make install-dev` |
| (re)install runit services | `make setup [ARGS=--autostart --dev]` |
| bring the stack up / down | `make start [ARGS=--dev]` / `stop [ARGS=--all]` (`make prod` / `make dev` are the cross-platform names) |
| service states + port probe | `make status` |
| alembic | `make migrate [ARGS=...]` |
| build both frontends | `make build-front` |
| pytest (native, SQLite in-memory) | `make test [ARGS=--stop-stack]` |
| lint (isort + flake8) | `make lint` |
| config templates vs references | `make stack-check` (pure Python, both platforms) |

Layout: `termux/.env.termux` (env overrides), `termux/nginx/{nginx,nginx-dev}.conf`
(`@VAR@` placeholders — never `${VAR}`, nginx owns `$uri`; they are the golden
references `tools/stackgen` checks against), `termux/scripts/*.sh`,
`termux/sv/*/run`. `$PREFIX/var/service/<svc>/` is a real directory; `run`/`log/run`
are symlinks into the repo, so `sv-enable`/`sv-disable` never write `down` markers
into the working tree.

Logs: app logs → `termux/logs/*.log`. **uvicorn tracebacks are NOT there** — uvicorn's
stderr goes through `svlogger` to `$PREFIX/var/log/sv/<svc>/current`; grep it first
when a request returns a bare `Internal Server Error`.

---

## Gotchas that will bite you again

- `REDIS_HOST` defaults to `"redis"` in `shared/config.py` → `termux/.env.termux` sets `127.0.0.1`.
- `entrypoints/auth/main.py` does not call `load_dotenv()` → every `sv/*/run` exports env
  itself (`export_shell_env` in `termux/scripts/lib.sh`, which loads `.env` then `.env.termux`).
- **`uv sync` is deliberately NOT used on Termux** — it builds every sdist in parallel and the
  kernel SIGKILLs the device with no error. `install.sh` runs `uv export --frozen` and installs
  **one package per `uv pip install --no-deps`**; `numpy`/`pandas` come from `pkg`
  (venv is created `--system-site-packages`). `lib.sh` exports `UV_NO_SYNC=1`, otherwise every
  `uv run`/alembic call starts a background `uv sync`; scripts call `.venv/bin/python` directly.
- The dev group cannot go through `uv sync`/`install.sh` (ipython → psutil refuses Android) →
  `make install-dev`. **`make lint-backend` does not work here** →
  `make lint` (isort + flake8 from the venv; `mypy` has no Termux package — run it on
  CI/PC; `black` is not a project check at all and must stay out of lint.sh).
- **abi3 wheels do not work on Termux** (no exported `PyBaseObject_Type`, no
  `NEEDED libpython3.14.so`); plain cp314 wheels are fine. `install.sh` excludes
  `cryptography` → replaced by the `python-cryptography` pkg, and `watchfiles` → no Android
  build, so `run-uvicorn.sh` serves **without `--reload` in dev**.
- **Heavy builds must run one at a time** (an 8-way ninja OOM-kills the device). Only
  `android_*` wheels are accepted — everything native compiles from sdist; Termux clang targets
  `android24` where bionic hides `csinl`/`cpowl` → `export_android_cflags()` raises the target;
  `maturin` needs `ANDROID_API_LEVEL` → `export_android_api_level()`.
- **The 7.6 GB shown by `free -m` is the whole device**, not ours. Mitigations already wired:
  `mysql/termux-memory.cnf` (installed by `setup-services.sh`: buffer pool 64M, `max_connections=50`)
  keeps the stack at ~375 MB; `test.sh` warns when the stack is up (`ARGS=--stop-stack`);
  after an OOM kill services stay `down` **without** `want up` — only `start.sh` brings them back.
- **"Session died, signal 9" = Android lmkd/iAware, not our code.** The heaviest Termux task is
  `opencode serve` (~500 MB), so the agent host dies first; `dmesg`/logcat give a non-root app
  nothing. Keep Termux foregrounded, exclude it from battery optimization, run
  `setup-services.sh --autostart`. A kill can take `runsvdir` itself → `sv status` says
  `fail: <svc>: runsv not running` while orphans (`ppid=1`) hold the ports: kill the orphans,
  `service-daemon start`, then `start.sh`.
- **Use `pgrep runsvdir`, never `pgrep -x`**: procps-ng 4.0.7 on this build makes `-x` always
  return 1; `service-daemon start` also returns 1 when the daemon is up → `|| true`.
- **`$0` in a `sv/*/run` script is the symlink in `$PREFIX/var/service/<svc>/`** — every run
  script resolves `_SELF="$(readlink -f -- "$0")"` first, else `lib.sh` resolves to
  `$PREFIX/var/scripts` and the service crash-loops (`down: <svc>: 1s, want up`, empty log)
  while `bash termux/sv/<svc>/run` by hand works.
- termux-services starts `runsvdir` only from a *login* shell's profile → in non-login shells
  `sv up` fails with `runsv not running`; `lib.sh` exports `SVDIR`/`LOGDIR` and provides
  `ensure_runit()`/`sv_up()`.
- `generate.sh` **reloads** a running nginx after `nginx -t` — `sv up` on an already-running
  service is a no-op, so a prod ↔ dev switch would keep serving the old server block.
- Apache's packaged `httpd` service listens on 8080 → keep it `down` (calculator owns that port).
- `sass-embedded` has no Android binary → `build-front.sh` swaps it for pure `sass` inside
  `node_modules` only.

---

## Stage D — Google Sheets → DB → API

Import is **native** here (no Docker `backend_admin`): nginx `:8090` → `/admin/api/` → backadmin `:8082`.

- **CLI auth** (no `.env.cli` — isolation keeps every file inside `termux/`; credentials from
  the root `.env`):
  ```bash
  cd Python && set -a && . ../.env && set +a \
    && export ADMIN_USER="$ADMIN_LOGIN" ADMIN_PASSWORD \
       GSHEETS_URL="$DEFAULT_GSHEETS_URL" \
       GOOGLE_SERVICE_ACCOUNT_PATH="../resources/backend_admin/google_service_account.json" \
       AUTH_API_URL="http://127.0.0.1:8090/api/user" \
    && .venv/bin/python -m cli login          # token -> ~/.opencode-token
  ```
- Every API-hitting CLI command needs the port: `CLISettings` defaults to `localhost` (port 80,
  Docker convention) → pass `--api-url http://127.0.0.1:8090/api` (route-query) or export
  `AUTH_API_URL` (login), else `ClientConnectorError: Cannot connect to host localhost:80`.
  `route-query` also requires `ADMIN_USER`/`ADMIN_PASSWORD` in the environment.
- **JWT expires** (~min) → after a long pause `401 {"detail":"Signature has expired"}` → re-run `login`.
- **Import**: `curl -X POST http://127.0.0.1:8090/admin/api/data/update-from-gsheets -H "Cookie: access_token_cookie=$(cat ~/.opencode-token)"`
  → `200 {"routesCount","routesInsertedCount","warnings":[...]}`. It is **idempotent** (merge on
  the fingerprint unique key): `routesCount` is the raw sheet row count, `routesInsertedCount`
  is what survived the date/point/price filters.
- **Code changes need `sv restart backadmin`** — no `--reload` (see gotchas).
- **Schema prerequisite**: `routes.comment`/`routes.timetable` must be `TEXT` (migration
  `v2_13_routes_text`, on the `fix/gsheets-import-and-route-query` branch) — otherwise the import
  dies with `(1406, Data too long for column 'timetable' at row 1)` on a 426-char voyage schedule.
  Apply with `make migrate`.
- **`route-query --weight` is in TONNES** (matched directly against `containers.weight_from/weight_to`
  0/24/28): `--weight 20000` matches nothing → use `--weight 20`.
- **Known, accepted data warnings** (owner's decision): 13 `МОРЕ` rows with enum values outside
  the schema are skipped with a warning, plus the usual `Не найден город или порт` /
  `Отсутствуют цены` rows.
