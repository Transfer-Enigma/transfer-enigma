# Admin CRUD API

Admin data-browser API. Routes: `entrypoints/admin/api/data_browser.py`,
prefix `/db` (auto-discovered), JWT via `Depends(request_auth)`. Currency
note: CRUD payloads are not currency-normalized yet (loader paths
normalize to UPPERCASE, see [`data-import.md`](./data-import.md)).

## Resources

| Resource | Endpoints | Fields |
|---|---|---|
| Companies | `GET/POST /db/companies`, `GET/PUT/PATCH/DELETE /db/companies/{id}` | `name: str` |
| Points | `GET/POST /db/points`, `GET/PUT/PATCH/DELETE /db/points/{id}` | `city, country, RU_city?, RU_country?` |
| Containers | `GET/POST /db/containers`, `GET/PUT/PATCH/DELETE /db/containers/{id}` | `size, type (free-form suffix), weight_from, weight_to, name` |
| Route Segments | `GET/POST /db/route-segments`, `GET /db/route-segments/stats`, `GET/PUT/PATCH/DELETE /db/route-segments/{id}` | composite: route fields + nested `prices[]` + `services[]`; delete removes prices and service prices with the segment |
| Services | `GET/POST /db/services`, `GET/PUT/PATCH/DELETE /db/services/{id}` | `name, internal_name, description, hint?, mandatory, default` |
| Drop-off | `GET/POST /db/drop-off`, `GET/PUT/PATCH/DELETE /db/drop-off/{id}` | `container_id, company_id, dates, price, currency` |
| Settings | `GET/POST /db/settings`, `GET/PUT/PATCH/DELETE /db/settings/{id}` | `group, name, description?, value_type, value?` |
| Cache Policies | `GET/POST /admin/api/cache/policies`, `GET/PATCH/DELETE /admin/api/cache/policies/{id}`, `POST .../{id}/invalidate`, `POST .../invalidate` | `source, entity, enabled, ttl`; details in [`../caching.md`](../caching.md) |

Point-synonym rules are CRUD resources too (`/db/point-synonyms`); their
validation specifics live in [`../point-synonyms.md`](../point-synonyms.md).

Containers (`/db/containers`) carry `size, type, weight_from, weight_to,
name`. `type` is a free-form suffix: create, patch, and the list filter
normalize it with strip/upper and reject anything that is not 1-6
alphanumeric characters with 422 (so `RF` and lowercase `hc` are fine). The uid `(size, type, weight_from,
weight_to)` — without `name` — is unique: a create/update/patch that
would duplicate it is 409. Deleting a container still referenced by a
price, a service price, or a drop-off is 409; an unused container
deletes normally.

Cargo reference lists are CRUD resources too: `/db/cargo-sanctions`
(`code, sanctioned, price_threshold?, threshold_currency?, description?`),
`/db/cargo-guards` (`code, guard_required, description?`) and
`/db/cargo-code-mappings` (`code, name`). Codes are digit prefixes
(leading zeros preserved); duplicate codes are rejected with 409.
See the cargo section in [`../routes-calculation.md`](../routes-calculation.md).

SOC rental rates are a CRUD resource too (`/db/rental-rates`):
`pickup_point_id, return_point_id, container_id, price?, currency?,
conversation_percents?, deposit_value?, deposit_currency?, free_days?,
daily_rate?, daily_currency?, effective_from, effective_to`. Both
points and the container must exist, the validity range must be
ordered, and the match tuple is unique (409 on duplicates).

Alternative-port links are a CRUD resource too (`/db/alternative-ports`,
fields `point_id, alternative_point_id`): both points must exist, a point
cannot be its own alternative, and the pair is unique (409 on duplicates).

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
