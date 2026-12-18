# Termux Port: Technical Workarounds

Why the Termux port is built the way it is: the Docker equivalence and
every platform workaround the scripts encode. Day-to-day usage is in
[`guide.md`](./guide.md).

## Docker equivalence

| Docker | Termux |
|---|---|
| `docker compose up` | `termux/scripts/start.sh` (reproduces `depends_on` order) |
| containers with shared DNS (`auth`, `calculator`, `backadmin`, `redis`) | loopback `127.0.0.1`, no DNS needed |
| `env_file:` in compose | `termux/.env.termux` layered over root `.env` by every script |
| entrypoint `envsubst` for nginx templates | `termux/scripts/render-nginx.sh` with `@VAR@` placeholders (never `${VAR}`: nginx owns `$uri` etc.) |
| mariadb image creates DB/user from `MYSQL_*` | `db-provision.sh` (idempotent `CREATE DATABASE/USER/GRANT` from `.env`) |
| `dbmigrator` container | `migrate.sh`, called from `start.sh` |
| builder image builds frontends | `build-front.sh` |
| `restart: always` | runit (`sv enable/disable`); one-shots never run under runit (`runsv` would restart them forever: equivalent of `service_completed_successfully`) |
| nginx on `:80` | **`:8090`** (no root: ports <1024 unavailable; backends stay on 127.0.0.1:8080/8081/8082) |
| `valkey/valkey:alpine` | `redis` package (no valkey server package in Termux; RESP is wire-compatible) |

Port map: nginx 8090; calculator/auth/backadmin 8080/8081/8082 on
loopback; MariaDB 3306; redis 6379; Vite dev on 5173/3001. The packaged
Apache `httpd` service also claims 8080: keep it `down`.

`$PREFIX/var/service/<svc>/` is a real directory; its `run`/`log/run` are
symlinks into the repo, so `sv-enable`/`sv-disable` markers never write
into the working tree. nginx is not under `termux/sv/`: the nginx package
ships its own service reading `$PREFIX/etc/nginx/nginx.conf`, which
`render-nginx.sh` rewrites.

## Environment layering

- `entrypoints/auth/main.py` does not call `load_dotenv()` (Docker covered
  it via `env_file:`), so every `sv/*/run` exports the environment itself:
  `export_shell_env()` in `lib.sh` loads root `.env`, then
  `.env.termux` (which sets e.g. `REDIS_HOST=127.0.0.1`, overriding the
  `shared/config.py` default `"redis"`).
- `/var/log/app` cannot be created without root. The log directory comes
  from settings instead: `Settings.LOG_DIR` (env `LOG_DIR`, default
  `/var/log/app` unchanged for Docker) in `shared/config.py`, read by
  `setup_logging()` in `shared/logger.py`; `export_shell_env()` sets
  `LOG_DIR` to `termux/logs/`. These two files are the port's only changes
  outside `termux/`.

## Python installs: no `uv sync`, system numpy/pandas

- PyPI serves only `android_*` wheels here; native packages
  (`numpy`, `pandas`, `cryptography`, `pydantic-core`, `uvloop`,
  `watchfiles`, `bcrypt`, `httptools`, `aiohttp`, ...) build from sdist.
- `uv sync` builds all sdists in parallel (ninja takes all cores; an
  isolated `pandas` build spawns its own `numpy` build) and the kernel
  SIGKILLs Termux with **no log line**. `install.sh` instead runs
  `uv export --frozen` and `uv pip install --no-deps` **one package at a
  time**; finished wheels stay in `~/.cache/uv`, so a killed install
  resumes. `lib.sh` exports `UV_NO_SYNC=1` so no `uv run`/alembic call
  starts a background sync; scripts call `.venv/bin/python` directly.
- `numpy`/`pandas` come from `pkg` (`python-pandas`); the venv is created
  with `--system-site-packages` to see them.
- The `dev` group cannot use that path either (`ipython` pulls `psutil`,
  which refuses Android): `install-dev.sh` installs it one by one with an
  exclusion list (`psutil`, plus packages already provided by `pkg`).
  `install.sh` exports with `--no-default-groups --group tests` for the
  same reason.
- `make lint-backend` does not work here (pre-commit builds isolated
  envs). `make -C termux lint` runs the same tools from the venv:
  `isort` (profile black, py314) and `flake8` with the project's plugins.
  `mypy` has no Termux package or wheels: it runs on CI/PC. `black` is
  intentionally not a project check (absent from
  `.pre-commit-config.yaml`).

## abi3 wheels do not load

The Termux `libpython3.14.so` does not export Python C-API symbols
(`PyBaseObject_Type` etc.) the way CPython binaries do, and abi3 wheels
do not link `libpython` at all, so `dlopen` fails. Plain `cp314` wheels
link and work. Two lockfile packages are abi3 and are deliberately not
installed into the venv:

| Package | Replacement |
|---|---|
| `cryptography` | `pkg install python-cryptography` (same version; the broken venv copy is uninstalled so it cannot shadow the system one) |
| `watchfiles` | none; needed only for `uvicorn --reload`, so dev serves without `--reload` |

## Native build flags

- Termux does not export `ANDROID_API_LEVEL`, but `maturin` requires it.
  `export_android_api_level()` derives it from
  `sysconfig.get_platform()` (e.g. `android-24-arm64_v8a`); the value must
  match pip's accepted tags exactly.
- Termux clang targets `android24`, where bionic hides long complex
  functions (`csinl`, `cpowl`, ...) behind `__ANDROID_API__` guards.
  `-D__ANDROID_API__=26` does not help (clang overrides it from the
  target); `export_android_cflags()` sets
  `CFLAGS`/`CXXFLAGS --target=aarch64-linux-android31` (the device SDK
  level) for compilation only.

## Memory: the device is the budget

- `free -m` shows the whole device (7.6 GB), not our share. Mitigations:
  `mysql/termux-memory.cnf` (installed by `setup-services.sh`:
  `performance_schema=OFF`, buffer pool 64M, `max_connections=50`) keeps
  MariaDB at ~81 MB and the whole stack at ~375 MB; `test.sh` warns when
  the stack is up (`ARGS=--stop-stack` stops it for the run).
- Run heavy jobs one at a time (installs, `pytest`, `npm ci`): parallel
  heavy builds OOM the device. After an OOM kill, services stay `down`
  without `want up`; only `start.sh` brings them back.

## Android kills the session (signal 9)

"Session died, signal 9" is Android `lmkd`/iAware, not the app: under
memory pressure the kernel kills the *heaviest* task, which during agent
work is the agent host itself (~500 MB), not our stack. `dmesg`/logcat
give a non-root app nothing. Mitigations: keep Termux foregrounded,
exclude it from battery optimization, run `setup-services.sh
--autostart`, hold `termux-wake-lock` while the stack is up.

A kill can take `runsvdir` itself: `sv status` then reports
`fail: <svc>: runsv not running` while orphan processes (`ppid=1`) hold
the ports (an orphaned nginx loops on `bind() ... Address already in
use`). Recovery: kill the orphans, `$PREFIX/bin/service-daemon start`,
then `start.sh`.

## runit and platform quirks

- **Never `pgrep -x`**: procps-ng 4.0.7 on this build always returns 1
  for `-x` even when `/proc/<pid>/comm` matches. `lib.sh` uses plain
  `pgrep runsvdir`; `service-daemon start` also returns 1 when already
  running, hence `|| true`.
- **`$0` is the symlink path**: runit launches
  `$PREFIX/var/service/<svc>/run`, so `dirname $0` resolves into
  `$PREFIX`, not the repo, and relative sourcing of `lib.sh` crash-loops
  the service (manual `bash termux/sv/<svc>/run` works, masking the bug).
  Every `run` script resolves `_SELF="$(readlink -f -- "$0")"` first.
- **Login shells only**: `termux-services` starts `runsvdir` from a login
  profile; in non-login shells `sv up` fails with `runsv not running`.
  `lib.sh` exports `SVDIR`/`LOGDIR` and provides `ensure_runit()`/`sv_up()`.
- **`render-nginx.sh` reloads** a running nginx after `nginx -t`:
  `sv up` on a running service is a no-op, so without the reload a
  prod/dev switch would keep serving the old server block.
- **No `/proc/net/tcp`**: `ss`/`netstat` show no connection table on
  Android; `status.sh` probes ports via `/dev/tcp`.
- **`sass-embedded` has no Android binary** (glibc only, and
  `process.platform` is `android`): `build-front.sh` swaps in pure `sass`
  inside `node_modules` only (`package.json`/`package-lock.json`
  untouched). The admin frontend already uses pure `sass`.
- **Orphaned apt lists**: the configured mirror and the cached lists can
  belong to different mirrors (`apt-cache policy nginx` shows no
  candidate). Fix: point `sources.list`/`x11.list` at
  `packages-cf.termux.dev` and `apt-get update`.
