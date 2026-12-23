# Point Synonyms

Canonical-name rules for points, applied at import (`LOAD`), in search
(`SEARCH`), and inside points responses (`SEARCH_MERGE`). Code:
`services/point_synonyms/apply.py`, `services/points/{fetch,group,merge}.py`,
admin CRUD in `services/crud/point_synonyms.py`.

## Model

- Stored in `point_synonyms` (`PointSynonymModel`): `lang` (`RU`/`EN`),
  `origin` (canonical name), `synonyms` (JSON array in a TEXT column),
  `apply_mode` (`LOAD`/`SEARCH`/`SEARCH_MERGE`).
- `(lang, origin, apply_mode)` is unique. Modes are independent: one pair
  may hold a LOAD, a SEARCH, and a SEARCH_MERGE row at the same time.
- Uniqueness follows the database collation. Production runs a `*_ci`
  collation (`DB_COLLATE`, default `utf8mb4_unicode_ci`), so case/accent
  variants collide there; the SQLite test DB compares case-sensitively.
  The generic CRUD unique check (`unique_fields` in
  `services/crud/base.py`) uses the same DB equality, so each environment is
  self-consistent. Reproducing MariaDB folding in SQLite is not feasible
  (SQLite `NOCASE` is ASCII-only); the divergence is documented, not tested.

## LOAD (import-time renaming)

- Replaces a **whole point name** (case-insensitive) with `origin` before
  import dedup and terminal merging. A rule never rewrites part of a name.
- Only a trailing bracketed group at the end of the cell is split off
  (`split_trailing_port`, the single definition of the port suffix, shared
  with grouping and merge); brackets elsewhere stay part of the name. The
  bracketed suffix is preserved on rename.
- Loaders impose no order (`load_synonym_rules` has no `ORDER BY`) and the
  first whole-name match wins in DB-returned order. A synonym shared by two
  origins resolves to whichever row comes first: consistent within one
  import, not guaranteed across databases. Treat a shared synonym as an
  admin-side collision.
- Column to rule language is passed by the caller as
  `columns: dict[str, str | None]`, built by `point_columns()`: `city`
  maps to EN, `RU_city` to RU, route point columns to `None`. `None`
  detects the language per value (majority Cyrillic to RU, majority Latin
  to EN, no letters leaves the value untouched); detection ignores the
  bracketed suffix.

## SEARCH (frontend filter rules)

- `GET /v3/points/synonyms` (`load_search_synonyms`, no imposed order)
  returns SEARCH rules; the frontend groups by language and matches
  order-insensitively.
- The endpoint requires an auth context (`get_auth_context`: demo header,
  then JWT). Anonymous callers get 401 only while user auth checks are
  enabled (`DISABLE_USER_AUTH_CHECK` off).

## SEARCH_MERGE (folding inside v3 points responses)

- Each `GET /v3/points/{departures,destinations,truck-departures,truck-destinations}`
  gathers points through `services/points/fetch.py` (the same service as
  v2: internal + FESCO, grouping, demo transforms), then folds with
  `merge_points_by_synonyms`. Rules load in a lazily opened session
  (`async with get_database().session_context()`), closed before the
  response: a `Depends` session would pin a pool connection during the
  slow gathering.
- A point joins a component when its name in the rule's language
  (`translates[lang.lower()]`, casefolded, trailing `(port)` suffix
  stripped) equals a rule `origin` or one of its synonyms. Matching is
  transitive: points linked through rules of different languages fold
  into one component too.
- Inside a component: `ids`/`external_ids` union (internal and FESCO
  points fold together); `companies` unioned as a `set[Company]` (frozen,
  hashes by `id` only, same rule as grouping); `ports` keyed by
  `(ids, external_ids)`, duplicate-key ports union their companies.
  Translations come from the canonical point (first member named after
  any rule's origin, else first member); a missing language is borrowed
  from a variant.
- Rules are re-sorted by `(lang, origin)` in Python inside
  `merge_synonym_points`: enum `ORDER BY` differs per database, so DB
  order must not decide the outcome. Per language, the first rule owns the
  rename and the origin (a second origin of the same language becomes an
  extra synonym); names are rewritten to that origin, port suffix
  surviving, even for a lone synonym point.
- Each response point carries `origin: dict[str, str]` (canonical name per
  rule language, keys `"RU"`/`"EN"`) and `synonyms: dict[str, list[str]]`
  (port-stripped, deduped per language). Untouched language: no key;
  untouched point: two empty objects.
- `/v2/points/*` is unchanged: SEARCH_MERGE applies only in v3.

## Import from a sheet

- `POST /data/update-from-gsheets*` also loads synonyms from one sheet
  (`DEFAULT_SYNONYMS_WS` in `shared/config.py`, default `None`;
  `.env.example` sets it to `СИНОНИМЫ`). Both handlers accept a
  per-request `synonyms_ws_name`; the admin UI sends none, so the env
  default applies.
- "Optional" means unset/empty only: then the sheet is not downloaded. A
  configured-but-missing worksheet fails the whole import with 503 before
  `load_data` runs. Gspread and XLSX sources share `download_data`, so a
  file import reads the sheet from the workbook too.
- Format is positional (first row is the downloader header, column names
  ignored): col 0 `origin`, col 1 `lang`, col 2 `type` (apply mode),
  cols 3+ one variant per cell. Cells are stripped (non-strings
  stringified, `NaN`/`None` to empty); blank rows are skipped; an
  origin-only row is valid. Parsing: `parse_synonyms_sheet` produces one
  `SheetSynonymRule` per row.
- A row is invalid (`InvalidSynonymRow` warning, row skipped, sheet row
  numbers via `errors_parser.py`) when: origin empty or bracketed anywhere,
  lang not RU/EN, type not an apply mode, or the detected script of the
  origin or any variant (majority Cyrillic/Latin) mismatches the declared
  language. One invalid variant invalidates the row. Origin-equal and
  duplicate variants are dropped; duplicate `(type, lang, origin)` rows
  merge variants in first-occurrence order.
- Upsert is by full triple, variants unioned stored-first; other modes of
  the same pair stay untouched; **nothing is ever deleted**. Persistence
  happens after the `load_on_warnings` gate with routes/dropp, so a
  blocked import persists no synonyms. LOAD sheet rules also apply
  in-memory to the importing run, appended after DB rules (DB rules win
  ties).
- See also [`admin/data-import.md`](./admin/data-import.md).

## Admin CRUD

Under `/admin/api/db/point-synonyms`; the list endpoint has no query
filters.

- Duplicate `(lang, origin, apply_mode)` triple: **409**, checked before
  the write by the generic `unique_fields` mechanism in `CRUDBase` (PATCH
  checks the effective triple the row would end up with); a lost race on
  the DB unique constraint is converted to the same 409 with rollback.
- `lang` and `apply_mode` are normalized with `.strip().upper()` on write
  (unknown `lang` fails schema validation: 422). `origin` is stripped
  before length constraints run.
- `origin` and every synonym must be bracket-free: `(`/`)` anywhere is
  422 (parsers split names at brackets). A synonym equal to the origin
  (case-insensitive) is dropped on create/update and by the loaders.
- An explicit `null` PATCH field is 422: omit the field to keep its value.

## User frontend

- `services/synonyms.ts` `loadSynonyms()` (lazy, one shared request via
  `getSynonyms()`; a failed load clears the shared promise so the next
  search keystroke retries, store stays empty, filter stays off) fills
  `stores/synonyms.ts`: `byLang` groups by language, `normalizedByLang`
  lowercases every name once. The store holds no loading logic.
- `filterPointOption` in `PointsSelect.vue`: first the point's own fold
  maps are checked in the search-input language (plain case-insensitive
  `includes`, so a folded point shows a single option for every variant);
  the query is cut at the first `(` and lowercased before all comparisons,
  including the label fast path. Otherwise a point matches when its
  displayed name (trailing bracketed suffix stripped) is an entry's
  `origin`/synonym **and** the search hits that entry's
  `origin`/synonyms. All four point fetchers call `/api/v3/points/...`
  for this reason.
- Search language: `detectLang()` in `helpers/lang.ts` (majority Cyrillic
  vs Latin letters, case-insensitive, no letters means no switch) counts
  only text before the first bracket, so a suffix never decides the
  language. The `PointsSelect` watcher writes it to the `lang` store
  (skipping the write-back of a selected label), so the point list
  (`point.translates[lang]`) follows the language being typed.
