# Admin CRUD API

Admin data-browser API. Routes: `entrypoints/admin/api/data_browser.py`,
prefix `/db` (auto-discovered), JWT via `Depends(request_auth)`. Currency
codes in CRUD payloads are normalized to UPPERCASE in the DTO validators
(`shared/models/crud/`), like the loader paths (see
[`data-import.md`](./data-import.md)). Item routes use a generic
`{entity_id}` path parameter in OpenAPI (URLs unchanged); effective
dates are serialized date-only (`YYYY-MM-DD`).

## Resources

| Resource | Endpoints | Fields |
|---|---|---|
| Companies | `GET/POST /db/companies`, `GET/PUT/PATCH/DELETE /db/companies/{id}` | `name: str` |
| Points | `GET/POST /db/points`, `GET/PUT/PATCH/DELETE /db/points/{id}` | `city, country, RU_city?, RU_country?` |
| Containers | `GET/POST /db/containers`, `GET/PUT/PATCH/DELETE /db/containers/{id}` | `size, type (DC/HC), weight_from, weight_to, name` |
| Route Segments | `GET/POST /db/route-segments`, `GET /db/route-segments/stats`, `GET/PUT/PATCH/DELETE /db/route-segments/{id}` | composite: route fields + nested `prices[]` + `services[]`; delete removes prices and service prices with the segment |
| Services | `GET/POST /db/services`, `GET/PUT/PATCH/DELETE /db/services/{id}` | `name, internal_name, description, hint?, mandatory, default` |
| Drop-off | `GET/POST /db/drop-off`, `GET/PUT/PATCH/DELETE /db/drop-off/{id}` | `container_id, company_id, dates, price, currency` |
| Settings | `GET/POST /db/settings`, `GET/PUT/PATCH/DELETE /db/settings/{id}` | `group, name, description?, value_type, value?` |
| Cache Policies | `GET /admin/api/cache/policies`, `GET/PATCH /admin/api/cache/policies/{id}`, `POST .../{id}/invalidate`, `POST .../invalidate` | `source, entity, enabled, ttl`; details in [`../caching.md`](../caching.md) |

Point-synonym rules are CRUD resources too (`/db/point-synonyms`); their
validation specifics live in [`../point-synonyms.md`](../point-synonyms.md).

## Architecture

Three layers, strictly downward imports:

- `entrypoints/admin/api/crud_factory.py`: `register_crud_routes()` — one
  generic factory registering list/get/create/update/patch/delete per
  resource (auth/session dependencies, payload → DTO, ORM → Response,
  domain-error mapping, optional `on_write` hook, and response-DTO
  caching under the `crud` cache policy: get/list read-through, writes
  flush the resource prefix and prime the get key after commit). It validates the
  resource configuration at import time (schema fields vs. model columns,
  filter columns, unique fields). `api/data_browser.py` is only the
  registration calls plus the explicit route-segments `stats` handler
  (registered before the factory's `{entity_id}` routes).
- `entrypoints/admin/schemas/data_browser.py`: response models only
  (`from_attributes=True`); no manual `from_model()` factories.
- `shared/models/crud/<entity>.py`: input DTOs (`*Create` plus explicit
  all-optional `*Patch` classes sharing validators via a common base;
  Patch differs explicitly for point-synonyms, route-segments and
  cache-policies).
  Normalization lives here: strip, typed `date`/enum fields, UPPERCASE
  currencies. Services and the entrypoint factory both import these DTOs.
- `services/crud/base.py`: generic
  `CRUDBase[ModelT, CreateT, PatchT]` returning ORM instances, with typed
  hooks (`validate_create/update/patch`, `before_delete`, `on_create/on_update`;
  `patch_nullable_fields` lists fields PATCH may clear with `""`) and
  `FilterDef` list filters (typed query params,
  optional enum conversion, multi-column OR). Domain errors
  (`CrudNotFoundError` → 404, `CrudConflictError` → 409,
  `CrudForbiddenError` → 403, `CrudValidationError` → 400) are defined in
  `services/crud/exceptions.py` and mapped by the factory.
- `services/crud/cached.py`: `CachedCRUDBase` adds DTO write-through on
  top: `sync_cache(event)` (scheduled by the factory's `on_write` hook
  after commit) writes the entity's cache DTO through the policy backend
  (keys/DTO conversion owned by the service; disabled policy = no-op).
  Only settings opts in for now (`CacheEntity.SETTINGS`, `SettingItem`
  DTO under key `(group, name)`); other entities stay on plain
  `CRUDBase`.
- `services/crud/<entity>.py`: declarative subclass per entity (model,
  DTOs, filters) plus hooks only for entity rules.

New resources follow this shape: input DTOs in `shared/models/crud/`,
response schema in `schemas/data_browser.py`, declarative service on
`CRUDBase`, one `register_crud_routes()` call.

## Route segments (composite)

`crud_route_segments.py` handles nested `prices[]` and `services[]` via the
`on_create`/`on_update` hooks (fully replaced on PUT); PATCH touches only
route-level fields. `load_options` eager-loads relations with
`selectinload` on get (and after writes). `RouteSegmentListResponse`
includes `is_through` and `container_owner`; `GET /db/route-segments/stats`
returns totals, type/through/owner distribution, and top-20 companies
(the service returns a typed `RouteSegmentStats` dataclass).

## Settings CRUD

In `services/crud/settings.py`:

- Value validation goes through `parse_setting_value` in
  `shared/models/setting.py` (the same function `SettingItem` uses) in the
  `validate_create`/`validate_update`/`validate_patch` hooks; failures
  raise a domain validation error (HTTP 400 via the factory).
- Create/update validate against the request's `value_type`. PATCH
  validates the new value against `value_type` from the request or, when
  omitted, the model's existing `value_type`.
- Locked settings (`model.locked`): group/name/type changes and deletion
  are 403; only `value` is editable.
- Writes sync the Redis cache write-through: the factory's `on_write`
  hook schedules `CRUDSetting.sync_cache` after commit (`CachedCRUDBase`),
  which sets the `(group, name)` key (same keyspace as
  `data/setings/cached.py` readers) and deletes the old key after a
  group/name rename. `get` by id warms the same key on a miss. All under
  the existing `settings` cache policy (seeded disabled).
