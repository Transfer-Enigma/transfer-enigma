# AGENTS.md: Transfer Enigma

Instructions for coding agents. Hard rules are summarized here; the linked
documents own the details. Read the architecture of the modules you are
about to edit before editing them.

> **Termux (Android) port** (commit prefix `Termux:`) lives in `termux/`:
> read [`docs/termux/guide.md`](./docs/termux/guide.md) (practice) and
> [`docs/termux/workarounds.md`](./docs/termux/workarounds.md) (technical
> decisions) before touching it.

## Contents

- [Commands](#commands)
- [Project overview](#project-overview)
- [Hard rules](#hard-rules)
- [Boundaries](#boundaries)
- [Documentation index](#documentation-index)
- [Project map](#project-map)
- [Keeping docs current](#keeping-docs-current)

## Commands

Run lint and the full test suite before every commit (see
[`docs/development/agents-pipeline.md`](./docs/development/agents-pipeline.md)).

| Task | Command |
|---|---|
| Test (full suite, Docker) | `make test` |
| Lint backend | `make lint-backend` |
| Lint frontends | `make lint-frontend` |
| Lint all | `make lint` |
| Prod stack | `make prod` |
| Hot-dev stack | `make dev` |
| Build images | `make build` |
| Alembic | `make alembic <args>` |

On Termux there is no Docker: use `make -C termux test` and
`make -C termux lint` instead (see the Termux guide).

## Project overview

Transfer Enigma calculates rail and sea container shipping routes, prices,
and service costs. Data sources: the internal database and the external
FESCO API. Partner demo links blur company names and apply profit
overrides; demo users authenticate via the `X-Demo-User-UID` header (no
JWT). Stack: three FastAPI services (user 8080, auth 8081, admin 8082), a
Vue 3 calculator, a React 19 admin app, MariaDB, Valkey (Redis), nginx.

## Hard rules

Process (canonical details and examples:
[`docs/development/agents-pipeline.md`](./docs/development/agents-pipeline.md)):

- One commit = one independent behavior change, with its tests and docs.
  Every commit is fully working; no dead code "for the future" (exception:
  ORM + migration for a new table land before the code that uses it).
- A bug born in the current branch is amended into the commit that caused
  it; a pre-existing `master` bug is fixed in separate commits *before*
  the feature commits. History stays linear: no fix commits on top.
- Before each commit: linters for the touched area and the **full**
  `make test` suite, both green.
- Branches `feature/`, `fix/`, `docs/` from `master`, kept current by
  rebase. Pull requests go only to `master`, opened only as **draft**.
- **Never merge a pull request yourself.** Merging is a human decision.
  No merge commits outside a PR, no direct pushes to `master`.

Commit format `<Prefix>: <description>`, English ASCII, subject describes
everything the commit does; body only in exceptional cases (what/why,
briefly, no file names, identifiers in single quotes):

| Prefix | Scope |
|---|---|
| `Auth Backend:` | `entrypoints/auth` only |
| `User Backend:` | `entrypoints/user` only |
| `Admin Backend:` | `entrypoints/admin` only |
| `Python:` | crosses multiple Python modules |
| `User Frontend:` | Vue app only |
| `Admin Frontend:` | React app only |
| `Database:` | Alembic migrations, SQL scripts |
| `Nginx:` | nginx config changes |
| `Docker:` | docker-compose changes |
| `Termux:` | the `termux/` port |
| `Docs:` | documentation only |
| `CI:` | CI/CD workflow changes |
| `Live Tests Data:` | `live-tests/data/` only |
| `Live Tests API:` | `live-tests/api/` only |
| `Live Tests UI:` | `live-tests/ui/` only |
| `Live Tests Quality:` | `live-tests/quality/` only |

Backend prefixes denote the owning subsystem, not the file path:
`Admin Backend:` covers `entrypoints/admin` and services used only by it
(e.g. `services/routes_loading`, `services/crud`). Use `Python:` when one
commit spans several subsystems (e.g. admin and user entrypoints together).

Code:

- Comments and commit messages: English, ASCII only. Comments are the
  exception, not the rule: at most one line, explaining *why*.
- Names of functions, variables, classes, and modules: maximally clear;
  a good name replaces a comment.
- Stay consistent with neighboring code: look at how similar things are
  implemented there first, reuse existing helpers, do not invent patterns.
- Never reference frontend from backend comments or vice versa. Inter-module
  comment references are undesirable, and reverse references (code
  referencing its callers) are forbidden; references may only point
  downward, at code the commented code itself uses.
- Currency codes are always UPPERCASE (`USD`, `EUR`, `RUB`, `РУБ`): any
  lowercase value from a sheet or URL param is normalized with
  `.strip().upper()` before lookup, so it can never raise "currency not
  found". Per-path normalization points: see the frontend architecture doc
  and the data-import doc.
- All merges go through pull requests. Dependencies are managed only via
  uv (`uv add`, `uv lock --upgrade*`); never hand-edit them or recreate
  `requirements*.txt` (see the infrastructure doc).

## Boundaries

Always:

- Read the architecture docs of the modules you edit first.
- Keep the change scoped to the task; anything unrelated is a separate commit.
- Update the document that owns your topic in the same commit (below).

Never:

- Merge a pull request, push to `master`, or create merge commits by hand.
- Commit secrets or `.env` files.
- Commit dead code for future use, or a commit that does not pass lint+tests.
- Disable or skip a failing test to make the suite pass.
- Edit generated or vendored output (frontend `dist/`, `node_modules/`).

Ask first (stop and confirm with a human):

- Adding a new runtime dependency.
- Changing an already-applied migration instead of adding a new one.
- Changing CI workflows (`.github/workflows/`).

## Documentation index

Read the document for your task before starting:

| Task | Read |
|---|---|
| Any agent work: branches, commits, tests, PRs | [`docs/development/agents-pipeline.md`](./docs/development/agents-pipeline.md) |
| Python backend layout, auth, models | [`docs/backend-architecture.md`](./docs/backend-architecture.md) |
| Admin (React) / user (Vue) frontend layout | [`docs/frontend-architecture.md`](./docs/frontend-architecture.md) |
| Docker, nginx, database, migrations, hot-dev | [`docs/infrastructure-architecture.md`](./docs/infrastructure-architecture.md) |
| Route assembly, feature flags, Query Domain | [`docs/features/routes-calculation.md`](./docs/features/routes-calculation.md) |
| Point synonyms (LOAD / SEARCH / SEARCH_MERGE) | [`docs/features/point-synonyms.md`](./docs/features/point-synonyms.md) |
| Redis caching, cache policies API | [`docs/features/caching.md`](./docs/features/caching.md) |
| CLI debugging tools | [`docs/features/cli.md`](./docs/features/cli.md) |
| Live testing (`live-tests/`) | [`docs/development/live-testing.md`](./docs/development/live-testing.md) |
| Admin CRUD resources | [`docs/features/admin/crud.md`](./docs/features/admin/crud.md) |
| Google Sheets / XLSX import | [`docs/features/admin/data-import.md`](./docs/features/admin/data-import.md) |
| Termux port in practice | [`docs/termux/guide.md`](./docs/termux/guide.md) |
| Termux technical decisions | [`docs/termux/workarounds.md`](./docs/termux/workarounds.md) |
| What the product does (non-technical) | [`README.md`](./README.md) |

## Project map

| Path | Holds |
|---|---|
| `Python/` | backend: three FastAPI services under `apps/entrypoints/`, shared kernel `apps/shared/`, business logic `apps/services/`, data sources `apps/data/`, CLI tools, Alembic migrations, tests |
| `live-tests/` | live tests against a running stack, each stage with its own environment |
| `Node/apps/user-frontend/` | Vue 3 calculator UI |
| `Node/apps/admin-frontend/` | React 19 admin dashboard |
| `Node/apps/old-user-frontend/` | legacy frontend, reference only |
| `config/` | nginx templates, database init/backups |
| `docs/` | all project documentation (see the index above) |
| `termux/` | Termux (Android) port: runit services, scripts, nginx configs |
| `scripts/` | development workflow scripts |

Published ports: nginx `${APP_PORT}` (80), admin frontend and user
frontend served as static or via Vite in dev; backends are internal only
(8080/8081/8082). See the infrastructure doc for the full topology.

## Keeping docs current

After every completed step (commit, config change, dependency update, new
file), update the document that owns the topic, in the same commit:

- Hard process rule changed: [`docs/development/agents-pipeline.md`](./docs/development/agents-pipeline.md)
  (and the summary here if it is an always-apply rule).
- Backend / frontend / infrastructure structure: the matching `*-architecture.md`.
- Feature behavior: its file under `docs/features/`.
- User-visible capability: [`README.md`](./README.md).
- Termux port: [`docs/termux/`](./docs/termux/guide.md).

If it is not in the documentation, it does not exist for future sessions.
