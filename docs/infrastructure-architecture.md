# Infrastructure Architecture

How the stack is assembled and deployed. Cache internals are in
[`features/caching.md`](./features/caching.md).

## Topology

Production (`docker-compose.yml`) runs these services:

| Service | Image / role | Exposure |
|---|---|---|
| `reverseproxy` | nginx (see Routing) | publishes `${APP_PORT}` to container 80 |
| `calculator` | user API (`entrypoints.user`, port 8080) | internal only |
| `auth` | auth API (`entrypoints.auth`, port 8081) | internal only |
| `backadmin` | admin API (`entrypoints.admin`, port 8082) | internal only |
| `initializer` | one-shot seeding, then exits | internal only |
| `database` | MariaDB | internal only (3306) |
| `redis` | Valkey alpine | internal only (6379) |
| `dbadmin` | phpMyAdmin | publishes `${ADMINER_PORT}` |

Startup order is enforced by `depends_on`: `calculator` and `backadmin`
start only after `initializer` completes successfully (`service_completed_successfully`),
and `initializer` waits for a healthy `database`. Dev compose files add the
two Vite frontends (`FRONTEND_PORT`, `ADMIN_FRONT_PORT`) behind the dev
nginx templates.

New infrastructure pieces go to the matching compose file (`docker-compose.yml`
for production, the hot-dev variants for development) and get a row in this
table.

## Nginx routing

Templates live in `config/nginx/conf/` and are rendered with environment
substitution. Production (`nginx.conf.template`, listens on 80 and 443 ssl):

| Location | Upstream | Purpose |
|---|---|---|
| `/api/user/` | `auth:8081` | login, token refresh, current user |
| `/api/` | `calculator:8080` | calculator API (routes, points, rates, demo) |
| `/admin/api/` | `backadmin:8082` | admin API (imports, CRUD, demo guests) |
| `/admin` | admin frontend static | admin UI |
| `/` | user frontend static | calculator UI |

Dev templates (`nginx-dev.conf.template`,
`nginx-dev-backend.conf.template`) proxy `/` and `/admin` to the Vite dev
servers (`frontend:${FRONTEND_PORT}`, `adminfront:${ADMIN_FRONT_PORT}`)
instead of static builds; backends keep the ports above.

## Docker build

`Python/Dockerfile` is multistage. The `uv` binary exists only in the build
stages (`builder`, `builder-tests`); runtime stages (`python-apps`,
`db-migration`, `test-runner`) derive from `python-base` and must not
contain uv. Build targets are declared in `docker-bake.hcl` (`python-apps`,
`db-migration`, `reverseproxy`, plus frontend builders).

Dependencies are managed with uv (`Python/pyproject.toml` + `Python/uv.lock`):

- `uv.lock` is the single source of truth, consumed `uv sync --frozen` in
  Docker. Never edit dependencies by hand and never recreate
  `requirements*.txt`; use `uv add` / `uv remove`, and
  `uv lock --upgrade-package <name>` (or `--upgrade`) from `Python/`.
- Dependency groups: runtime `[project]` dependencies; `dev` (linting,
  pre-commit, ipython); `tests` (pytest, pytest-asyncio, httpx, aiosqlite).

## Hot development mounts

Hot-dev compose files bind-mount sources per directory over the image
(mounting all of `apps/` would hide `/workspace/.venv`).

Rule: when adding a new top-level package under `Python/apps/`, add an `:ro`
bind mount for it to the affected services in **both**
`docker-compose.hot-dev.yml` and `docker-compose.hot-dev.backend.yml`:
otherwise the container imports the stale image copy and fails with
`ModuleNotFoundError`.

Currently mounted: `entrypoints/{user,admin,auth,initializer}`, `data/`,
`shared`, `services` (in `hot-dev.yml`, `data/` and `services/` are mounted
whole for calculator/backadmin; in `hot-dev.backend.yml` also whole, except
`initializer`, which mounts `data/cache`, `data/setings`, and `services/`
per directory). Alembic files are not mounted: for a new migration, rebuild
`db-migration` (`docker buildx bake db-migration`) and run
`docker compose -f docker-compose.migrate.yml run --rm dbmigrator upgrade head`.

## Database and migrations

- MariaDB via SQLAlchemy async + `aiomysql`; all models share one
  declarative `Base`. Connection settings come from the environment
  (`DB_HOST`, `DB_PORT`, `DB_USER`, `DB_PASS`, `DB_NAME`, `DB_COLLATE`).
- Migrations: Alembic, in `Python/alembic/versions/` (excluded from
  pre-commit). Run them with `make alembic <args>` or the `dbmigrator`
  service from `docker-compose.migrate.yml`.
- Tests never run migrations.

## CI and deployment

Workflows follow a naming convention: `run-*` are PR-time gates,
`call-*` are reusable (`workflow_call`) building blocks, `pipe-*` are the
entrypoints a human triggers. Shared steps live in composite actions under
`.github/actions/`; path filtering for PR gates lives in the single
`changes-filter` action. Docker layer caching uses per-target scopes
(`type=gha,scope=<target>`), Node uses the setup-node npm cache plus an
ESLint cache, Python uses the uv cache plus a pre-commit env cache.

Releases are **release → deploy**: publishing a GitHub release creates the
git tag and triggers `pipe-release-deploy` (checks → build/tag push → deploy
via SSH). Images are pushed with the version tag and a `sha-<short>` alias;
the moving `latest`/`latest-stable` aliases are promoted only after a
successful deploy, and prereleases never move them. The same pipe can be
dispatched manually against an existing tag (rebuild, optional deploy).

For the common case, `pipe-create-release` does the whole flow from one
dispatch (bump type patch/minor/major): it bumps the version files
(`pyproject.toml`, `uv.lock`, both `package.json` files and their lockfiles,
via `scripts/bump_version.py`) on a `release/vX.Y.Z` branch, runs the checks
and the build on that branch, opens a pull request and squash-merges it,
then creates and publishes the GitHub release (notes are auto-generated and
can be edited afterwards) and deploys it. This needs squash merging enabled
in the repo settings and the GitHub Actions actor allowed to merge to
master (ruleset bypass, or a PAT secret instead of `GITHUB_TOKEN`); the
checks inside the pipe, not PR status checks, are the merge gate because
token-created PRs do not trigger workflows. Re-running after a failure is
safe: an open bump PR is reused, and a bump already merged is detected on
master and skipped.

The server never creates git tags: `scripts/prod-update.sh` only checks out
an existing tag, records the previous tag in `.deploy-state`, pulls images,
runs migrations to the image head (upgrading or downgrading, verified
against the database revision), restarts the stack and smoke-verifies it.
On deploy failure the pipeline rolls back to the recorded previous tag and
drafts the failed release back; `pipe-rollback` rolls back manually to the
recorded state or to an explicitly given tag.

The image namespace is the single `DOCKER_REGISTRY` variable
(`docker-bake.hcl`, both compose files, CI inputs; default
`danielgreen1806` on Docker Hub, so a registry switch needs no code edits
and a server-side `docker login` only).

Bootstrap note: the release pipeline itself must land on the default branch
before the first release is published (a `release` event only triggers
workflows present on the default branch); verify it once with a manual
dispatch against a throwaway tag with deploy off.

## Configuration

- The root `.env` is the single environment file for the compose stack
  (`.env.example` documents the variables); services receive it via
  `env_file`. Runtime paths such as `RESOURCES_BASE_PATH=/workspace` are set
  per service in compose.
- Application-level settings (feature flags, cache policies) are database
  rows seeded by the initializer, not env vars; defaults live in code.
