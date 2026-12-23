# Backend Architecture

Where Python code lives and where new code belongs. Feature internals live
under [`docs/features/`](./features/routes-calculation.md).

Import root is `Python/apps` (`pythonpath = ["apps"]` in `pyproject.toml`):
modules are imported as top-level `shared.*`, `entrypoints.*`, `services.*`,
`data.*`: no `apps.` prefix.

## Entrypoints

Three FastAPI services plus a one-shot initializer. Ports are internal to the
Docker network (see the infrastructure doc for exposure).

| Service | Module | Port | Responsibility |
|---|---|---|---|
| auth | `entrypoints.auth.main:app` | 8081 | login, token refresh, logout, current user |
| user | `entrypoints.user.main:app` | 8080 | route calculator API (routes, points, rates, demo) |
| admin | `entrypoints.admin.main:app` | 8082 | data management: imports, CRUD, demo guests, cache policies |
| initializer | `entrypoints.initializer.main` | one-shot | seeds settings, cache policies, system roles, and the optional bootstrap admin, then exits |

Router auto-discovery: any module under an entrypoint's `api/` exposing
`router = APIRouter(...)` is picked up automatically. New user-facing
endpoints go to `entrypoints/user/api/v2/` or `api/v3/`; new admin endpoints
to `entrypoints/admin/api/`.

## Module map

| Package | Holds |
|---|---|
| `cli/` | CLI debugging tools over the HTTP APIs (see [`features/cli.md`](./features/cli.md)) |
| `entrypoints/auth/` | auth service only; no business logic |
| `entrypoints/user/api/v2/`, `api/v3/` | versioned calculator endpoints; v3 adds SSE route streaming and folded points |
| `entrypoints/user/dependencies/` | `auth.py` (JWT), `auth_context.py` (JWT + demo header) |
| `entrypoints/user/schemas/` | request/response schemas for the user API |
| `entrypoints/user/utils/` | small helpers (`group_points.py`) |
| `entrypoints/admin/api/` | thin routes only: imports, DB dump/load, demo guests, settings, cache policies |
| `entrypoints/admin/schemas/` | Pydantic request/response models, `from_model()` factories |
| `entrypoints/admin/dependencies/` | JWT auth dependency |
| `services/routes/` | route calculation orchestration (`calculate_routes`) |
| `services/points/` | points gathering, grouping, synonym folding (`fetch.py`, `group.py`, `merge.py`) |
| `services/point_synonyms/` | synonym rules application (`apply.py`) |
| `services/crud/` | admin CRUD services: `base.py` (`CRUDBase`, `FilterDef`) + one module per entity |
| `services/routes_loading/` | Google Sheets / XLSX import pipeline (see [`features/admin/data-import.md`](./features/admin/data-import.md)) |
| `services/rates/` | currency rates: CBR first, cache fallback |
| `services/demo/` | demo profit and currency conversion |
| `services/cache/` | `CacheBackend`, `CacheRegistry`, policy refresh, seeding (see [`features/caching.md`](./features/caching.md)) |
| `services/settings/` | settings seeding (`ensure_settings`) |
| `services/db_management/` | DB dump / erase / load for the admin API |
| `shared/config.py`, `database.py` | settings object; async engine, `Base`, session context |
| `shared/models/` | domain DTOs: `route_entities.py`, `setting.py`, `cache.py`, `point.py`, `group_points.py` |
| `shared/orm/` | SQLAlchemy models and enums, one module per table |
| `shared/repositories/` | small read helpers above ORM (`demo_guest.py`, `setting.py`) |
| `shared/concurrency/` | `Locker` ABC with `LocalLocker` and `RedisLocker` |
| `shared/redis_client.py` | async Redis singleton (`get_redis` / `get_redis_client`) |
| `shared/setting_definitions.py` | default settings rows, seeded by the initializer |
| `data/internal/` | internal DB data source: `aggregators/` (containers, points, routes) |
| `data/fesco/` | FESCO API adapter: `api_client/` + per-entity cache backends in `cache.py` |
| `data/cache/` | cache primitives: storage protocol/local/redis, default policies |
| `data/setings/` | settings cache-aside layer over Redis (note: one `t`) |

### Dependency rules

Dependencies point down one way; each layer imports only what is below it:

| Layer | May import | Used by |
|---|---|---|
| `entrypoints/*` | own `schemas/` and `dependencies/`, `services/`, `shared/`; `data/` only for the settings cache helpers | nobody (top level) |
| `services/*` | `shared/`, `data/*` | entrypoints (user, admin, initializer; auth uses none) |
| `data/*` | `shared/` | services (and entrypoints for the settings cache) |
| `shared/*` | nothing from the layers above | every layer |

Rules:

- An entrypoint never imports another entrypoint. Handlers use their own
  entrypoint's schemas and dependencies only.
- API versions are independent: `v3` must not import `v2` handler code.
  Logic shared between versions moves down into `services/` (the points
  gathering in `services/points/fetch.py` is the pattern).
- Services take plain arguments (and a session where needed). They must
  not accept FastAPI dependencies (`Depends`, `Request`, headers).
- Never import a private name (leading underscore) from another module.
- New shared logic goes to `shared/`; logic used by one entrypoint stays
  in that entrypoint or in `services/`; data-source specifics stay in
  `data/`.

Current exceptions (verified in code; do not add new ones):

- `services/crud/*` import schemas from `entrypoints/admin/schemas/`, and
  `services/demo` imports from `entrypoints/user/schemas/`: services
  depend upward on entrypoint schemas.
- `services/crud/*` and `services/points/fetch.py` raise
  `fastapi.HTTPException`.
- The user v2 routes handler imports the private `_strip_demo_fields`
  from `services/routes/calculation.py`.
- `data/fesco/cache.py` and `data/setings/cached.py` import the cache
  backend and registry from `services/cache/`.

## API versioning

- User API is URL-versioned: `/v2/`, `/v3/`. Auth and admin APIs are not
  versioned.
- `/v3/routes/calculate` (POST) is an SSE endpoint: each route or error is
  yielded as an event when ready.
- `/v3/points/*` mirrors `/v2/points/*` and folds points by `SEARCH_MERGE`
  synonyms; each point carries `origin` and `synonyms` fold maps. Details:
  [`features/point-synonyms.md`](./features/point-synonyms.md).

## Auth and demo guests (backend)

- Accounts live in the `users` table and reference a customizable `roles`
  row (`shared/security.py` holds the permission catalog). Each user has
  exactly one auth method: `password` (JWT) or `api_key` (single key,
  presented in the `X-API-Key` header; only its HMAC-SHA256 hash is stored).
- Login sets httpOnly JWT access and refresh cookies; the frontend refreshes
  via `POST /token/refresh`. Tokens carry `uid`, `role_id`, `role_slug`, and
  `token_version` claims; credential or method changes bump `token_version`
  and invalidate outstanding tokens. The env pair `admin_login`/
  `admin_password` is optional: only when both are set does the initializer
  (not the auth service) seed the system roles and create that account as
  `admin`, and only if no such user exists yet — login never falls back to
  the env pair. `GET /me`
  resolves either an API key or a JWT and returns the effective permissions.
- The permission catalog in `shared/security.py` is the set of codes endpoint
  checks can use; the system `admin` role holds `*` (all current and future
  codes). Custom roles grant a subset. Role membership is assignable per
  user, so new roles need no code change.
- The admin service resolves a principal per request (`X-API-Key` first,
  then JWT, both re-checked against the DB for account state, method, and
  `token_version`; an invalid API key never falls back to the JWT) and
  gates every endpoint with `require_permission(...)`: справочники
  `data.read/write` (the `/db/settings` block is `settings.read/write`),
  `data.import`, `db.dump/load/erase`, cache `read/invalidate/write`,
  and demo guests `demo.read/write`. User and role management lives in
  `api/users.py` / `api/roles.py` (`users.read/write`, `roles.read/write`);
  the initializer seeds system roles plus the optional bootstrap admin
  (see `services/users/seed.py`).
- Demo users authenticate with the `X-Demo-User-UID` header only: the auth
  service is not involved. `get_auth_context` (in `entrypoints/user`) checks
  the header first, falls through to JWT via `request_auth` when the header
  is absent or matches no guest row (an unknown demo UID never yields an
  anonymous context), and returns an `AuthContext` with profit overrides.
- V2 endpoints depend on `get_auth_context`; demo endpoints are
  `POST /api/v2/demo/validate` and `GET /api/v2/demo/feature-flags`.
  The same context now also carries the authenticated principal (API key
  first, then JWT, both resolved against the DB): a non-demo caller needs
  the `calculator.access` permission, otherwise the dependency returns 403.
  Demo contexts keep zero permissions and their profit/blur behaviour.
- Profits (`sea_profit`, `rail_profit`) are applied in `services/demo/` for
  demo users only. Blurred company display is a frontend concern.

## Domain models

`shared/models/route_entities.py` (Pydantic V2 `BaseModel`, used as both
domain objects and response schemas):

- `PriceItem`: internal multi-price format, always carries `value: float`.
- `OnePrice`: FESCO single-price format with `beginCond` / `finishCond`
  (sea segments only).
- `RouteSegment.prices` is `list[PriceItem]`, `OnePrice`, or `None`.
- `ContainerItem`, `ServiceItem`, `DropItem`, `RouteResult` live alongside.

`shared/models/setting.py`:

- `SettingItem(id, group, name, description?, value_type, value, locked)`;
  `value` is converted from the DB string by the `_parse_value` validator
  (`INT`/`FLOAT`/`BOOL`/`JSON`).
- `parse_setting_value(value, value_type)` is the standalone conversion used
  by the validator and by admin CRUD validation.
- `locked=True` blocks rename, type change, and deletion; only `value`
  stays editable.

`entrypoints/user/schemas/errors.py`: `RouteError(error_type, error_text,
source?)`: services raise without `source`; points handlers pass
`"internal"` / `"external"`.

## Service / API separation

- `services/` does data work: fetching, aggregating, manipulating
  (e.g. `_strip_demo_fields` in `services/routes/calculation.py`).
- `entrypoints/user/api/` handlers do format conversion only:
  `calculate_routes()` returns raw models plus errors, and the v2 routes
  handler owns `_route_result_to_tuple`, `_normalize_routes`, and
  `_apply_demo_transforms`. Models are returned as-is; there is no response
  flattening layer.
- No duplicate response models: `entrypoints/user/schemas/routes.py` imports
  `RouteSegment`, `DropItem`, `ServiceItem` from
  `shared.models.route_entities`.

## ORM and enums

- All SQLAlchemy models and enums are in `shared/orm/`, one module per table,
  on the shared `Base` from `shared/database.py`.
- Database sessions: `async with db.session_context() as session`:
  auto-commits on exit, auto-rollbacks on exception.
- Enum declarations carry only `validate_strings=True`. Never add
  `create_constraint` / `check_constraint`: on MariaDB the native `ENUM`
  already enforces the values (a `CHECK` is a no-op for enums, and
  `check_constraint` is not even a recognized `Enum` kwarg). Applied
  migrations are history and keep their flags.
- `users` and `roles` tables back accounts and customizable roles: a user
  references a role by `role_id`, and the role carries its permission list.
  System roles (`admin`, `manager`, `user`) are seeded by the migration.
- ORM float columns pin `Float` explicitly: `mapped_column()` without a type
  resolves to `Double` (`DOUBLE` on MariaDB) while the migrations use
  `sa.Float()` (`FLOAT`, single precision), so autogenerate perpetually
  proposes `FLOAT -> DOUBLE` and `create_all` schemas diverge from migrated
  ones. Pin `Float` for the price/weight columns (`containers.weight_from/to`,
  `drop.price/conversation_percents`, `prices.value/conversation_percents`,
  `service_prices.price`).

## Concurrency primitives

`shared/concurrency/` prevents duplicate concurrent work:

- `Locker` (ABC): sync/async acquire/release, context managers, and the
  `@locked` / `@alocked` decorators.
- `LocalLocker`: in-process lock; used by `CacheBackend` writes.
- `RedisLocker`: distributed lock via `SET NX EX` (async only).
- `TaskAlreadyRunningError`: raised on re-acquire.
