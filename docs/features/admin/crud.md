# Admin CRUD API

Admin data-browser API. Routes: `entrypoints/admin/api/data_browser.py`,
prefix `/db` (auto-discovered), gated by `Depends(require_permission(...))`
(API key or JWT principal resolved per request). Currency
note: CRUD payloads are not currency-normalized yet (loader paths
normalize to UPPERCASE, see [`data-import.md`](./data-import.md)).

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
| Cache Policies | `GET/POST /admin/api/cache/policies`, `GET/PATCH/DELETE /admin/api/cache/policies/{id}`, `POST .../{id}/invalidate`, `POST .../invalidate` | `source, entity, enabled, ttl`; details in [`../caching.md`](../caching.md) |
| Users | `GET/POST /users`, `PATCH /users/{id}`, `POST /users/{id}/api-key/rotate`, `DELETE /users/{id}/api-key` | `login, auth_method (password\|api_key), role_id, is_active`; there is no hard delete — deactivation only |
| Roles | `GET/POST /roles`, `PATCH/DELETE /roles/{id}`, `GET /roles/permissions` | `slug, name, is_system, permissions[]` (permission codes from `shared/security.py`) |

Point-synonym rules are CRUD resources too (`/db/point-synonyms`); their
validation specifics live in [`../point-synonyms.md`](../point-synonyms.md).

## Architecture

- `api/data_browser.py`: thin route definitions only, delegates to the
  service layer.
- `schemas/data_browser.py`: all Pydantic request/response models with
  `from_model()` classmethods.
- `services/crud/base.py`: generic `CRUDBase` template (ABC) with `list`,
  `get`, `create`, `update`, `patch`, `delete`, plus filter definitions
  via `FilterDef`.
- `services/crud/<entity>.py`: per-entity services overriding
  `_build_instance`, `_apply_update`, `_apply_patch` for entity-specific
  conversion (strip, enum/date parsing, nested prices/services).

New resources follow this shape: schema with `from_model()` in
`schemas/data_browser.py`, service in `services/crud/` on `CRUDBase`, thin
routes in `data_browser.py`.

## Users and roles

Lives in `api/users.py` / `api/roles.py` (not the generic CRUD factory:
credential lifecycle and role guards are endpoint logic). Each user has
exactly one auth method. Creating or rotating an API-key user returns the
plaintext key once; only its hash is stored. Guards: nobody can deactivate
or re-method themselves, the last active system `admin` cannot be removed
or demoted, the system `admin` role is immutable, other system roles can be
renamed/re-permissioned but not deleted, and a role assigned to users
cannot be deleted. Custom roles cannot hold the `*` wildcard.

## Route segments (composite)

`crud_route_segments.py` overrides `create`/`update` to handle nested
`prices[]` and `services[]` (fully replaced on PUT); PATCH touches only
route-level fields. `get` eager-loads relations with `selectinload`.
`RouteSegmentListResponse` includes `is_through` and `container_owner`;
`GET /db/route-segments/stats` returns totals, type/through/owner
distribution, and top-20 companies.

## Settings CRUD

In `services/crud/settings.py`:

- Value validation goes through `parse_setting_value` in
  `shared/models/setting.py` (the same function `SettingItem` uses);
  failures raise 422.
- Create/update validate against the request's `value_type`. PATCH is
  overridden: it loads the model first and validates the new value
  against the model's existing `value_type`.
- Locked settings (`model.locked`): group/name/type changes and deletion
  are 403; only `value` is editable.
- Writes sync the Redis cache via `BackgroundTasks`
  (`set_settings_cache` / `delete_settings_cache`), including deleting
  the old key after a group/name rename.
