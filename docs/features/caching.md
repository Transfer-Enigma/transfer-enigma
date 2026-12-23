# Caching

Redis-backed caching for rates, settings, and FESCO responses. Code:
`shared/redis_client.py`, `data/cache/`, `services/cache/`,
`data/setings/` (settings cache-aside; note the one-`t` package name).

## Client and storage

- `shared/redis_client.py`: async singleton via `get_redis()` /
  `get_redis_client()`, connection pool from `redis.asyncio`,
  `decode_responses=True` (values are JSON strings). Config: `REDIS_HOST`,
  `REDIS_PORT`, `REDIS_DB`, `REDIS_PASSWORD`.
- `data/cache/storage/protocol.py`: `CacheStorage` protocol (`get`, `set`,
  `delete`, `delete_prefix`, `keys`).
- `data/cache/storage/local.py`: in-process storage; `ttl=None` means no
  expiry (invalidated explicitly). `redis.py`: Redis-backed storage.
- `services/cache/backend.py`: `CacheBackend(storage, entity, policies)`
  with `get` / `set` / `delete` / `set_async` / `silent_set_async`. Keys
  are built as `[source:]entity:parts` (source from the policy; `None` for
  single-source entities). Also exports `cache_prefix(entity, source)` and
  `flush_cache(storage, entity, source)`. `entries(limit)` reads back up
  to `limit` key/value pairs of one policy (admin entries endpoint).

## Policies

- `shared/models/cache.py`: `CacheEntity` StrEnum (`departures`,
  `destinations`, `containers`, `routes`, `points`, `rates`, `settings`,
  `crud`, plus `*_TODAY` variants) and `CachePolicy` (`source`, `entity`,
  `enabled`, `ttl`).
- `data/cache/cache_policies.py`: default policy rows, `ensure_cache_policies()`
  (creates missing rows only), `MULTI_SOURCE_ENTITIES`, `is_multi_source()`.
  Defaults: all FESCO entities enabled (TTL 600s to 86400s by entity), all
  `internal` entities disabled, `rates` enabled, `settings` and `crud`
  disabled.

## Registry and refresh

`services/cache/registry.py`:

- `CacheRegistry.load()` reads policies from the `cache_policies` table,
  validates source/entity combinations, and rebuilds backends **only when
  the policy set changed** (returns `True` then). An unchanged refresh
  keeps in-flight `silent_set_async` writes alive.
- `registry.backend(entity, source=None)` returns or builds a backend;
  `get_cache_registry()` is a per-process singleton. There is no local
  policy cache.
- `services/cache/refresh.py`: both user and admin reload policies every
  `CACHE_POLICIES_REFRESH_INTERVAL_SECONDS` (default 10, `0` disables).
  Admin also reloads immediately after cache-policy writes; the
  calculator is the only process that waits for the periodic refresh.
- `services/cache/seed.py`: `do_seed()` wrapper for the initializer.

## Key scheme

Storage key is `[source:]entity:parts`; TTL always comes from the policy.

| Data | Source | Entity | Key pattern |
|---|---|---|---|
| Currency rates | (none) | rates | `rates:latest` |
| FESCO departures | fesco | departures | `fesco:departures:{date}` |
| FESCO destinations | fesco | destinations | `fesco:destinations:{date}:{dep_id}` |
| FESCO routes | fesco | routes | `fesco:routes:{date}:{dep}:{dest}:{wte_ids}` |
| FESCO containers | fesco | containers | `fesco:containers:{date}:{dep_id}:{dest_id}` |
| FESCO departures (today) | fesco | departures_today | `fesco:departures_today:{date}` |
| FESCO destinations (today) | fesco | destinations_today | `fesco:destinations_today:{date}:{dep_id}` |
| FESCO routes (today) | fesco | routes_today | `fesco:routes_today:{date}:{dep}:{dest}:{wte_ids}` |
| FESCO containers (today) | fesco | containers_today | `fesco:containers_today:{date}:{dep_id}:{dest_id}` |
| Settings | (none) | settings | `settings:{group}:{name}` |
| Admin CRUD responses | (none) | crud | `crud:{resource}:{id}` / `crud:{resource}:__list__:{filter_hash}` |

**Today-policy fallback** (`data/fesco/cache.py`, `get_*_backend(date)`):
when `date` is today but the `*_today` policy is missing or disabled, the
base-entity backend is used instead (base keys, base TTL). To disable
caching entirely, disable the base policy.

## Settings cache (transparent)

`data/setings/cached.py` implements cache-aside for DB-backed settings:

- `get_setting_cached(group, name, *, session=None)`: Redis, then DB, then
  a fire-and-forget cache write.
- `set_settings_cache(item)`, `delete_settings_cache(group, name)`.
- Both lifespans (user and admin) call `get_redis_client().init()`,
  `get_cache_registry().load()`, and run the policy refresh loop.
- Admin settings CRUD writes through to the cache after commit:
  `CachedCRUDBase.sync_cache` (in `services/crud/cached.py`, owned by
  `CRUDSetting`) is scheduled by the CRUD factory's `on_write` hook via
  `BackgroundTasks`, so changes are visible immediately under the same
  `settings:{group}:{name}` keys.

## Rates flow

1. Always try the CBR API first (`ExchangeRates`).
2. On success: return `(rates, today)` and write to Redis via
   `CacheBackend(CacheEntity.RATES)` in a background task.
3. On failure: fall back to Redis, returning `(rates, cached_date)`.
4. Both fail: `RuntimeError`.

`GET /v2/rates` returns `{rates: {...}, updated_at: "YYYY-MM-DD"}`. Rate
aliases `RUB` = `RUR` = `РУБ` = 1 are injected by `services/rates/get.py`.

## Admin cache policies API

Under `/admin/api/cache/policies`:

- `GET` list (filter by source, entity); `GET /{id}` single policy.
- `POST` create (validates source/entity); flushes that entity/source cache.
- `PATCH /{id}`: `enabled` and `ttl` only (`source`/`entity` rejected,
  `ttl >= 1`); changing `enabled` does not delete cached data.
- `DELETE /{id}`: deletes the policy and flushes its cache.
- `POST /{id}/invalidate`: remove every value of one policy, returns
  `{deleted: N}`. `POST /invalidate`: same for all policies.
- `GET /{id}/entries?limit=50`: read-only listing (`limit` 1..500), values
  exactly as stored.

Every policy write calls `registry.load()` in the admin process, so admin
settings-cache writes honor the new policy immediately. Other processes
pick changes up at the next periodic refresh; a disabled policy stops
calculator reads/writes then, and its keys expire by TTL. Resource CRUD
details: [`admin/crud.md`](./admin/crud.md).

## Seeder

The one-shot `initializer` service runs `ensure_settings()` and
`ensure_cache_policies()`; both create only
missing rows and never touch existing ones. `calculator` and `backadmin`
start only after it completes.

## Pitfalls

- `find_all_paths` in the FESCO routes client must call `list(data)`:
  `transform_routes` returns a consumable `map`, and exhausting it in
  `silent_set_async` would leave nothing to return. Points and containers
  fetchers return plain JSON, so they are safe.
- Redis in compose: Valkey alpine, AOF+RDB persistence, `volatile-lru`,
  512mb maxmemory (128mb in the test profile).
