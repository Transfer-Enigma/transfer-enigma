# Admin Data Import

Importing routes (and point synonyms) from Google Sheets or an uploaded
XLSX: `POST /admin/api/data/update-from-gsheets*` in
`entrypoints/admin/api/routes_loading.py`. Pipeline in
`services/routes_loading/`: `processor.py` (dataframe cleanup, defaults,
point/service sheets), `detail/uploader.py` (ORM creation:
`create_route`, `create_route_service`, `create_dropp`, `load_synonyms`),
`detail/helpers.py` (date/number helpers), `errors_parser.py` (warning
rendering).

The mapping from uploader fields to spreadsheet columns is the unlocked JSON
setting `data-import:uploader-fields-config`, seeded by the initializer.

## Date normalization (single point)

`format_date()` in `detail/helpers.py` normalizes the validity start/end
columns:

- `datetime` / `date` / `pandas.Timestamp` cells become `YYYY-MM-DD`
  (time part cut). This matters because the XLSX path (`pandas.read_excel`)
  yields real `Timestamp` objects, while Google Sheets yields strings.
- Strings: ISO, `DD.MM.YYYY`, `DD-Mon-YY`, `DD.Mon` (current year).
- Unknown/invalid: `None`; the row is dropped with an
  `UnsupportedDateFormat` warning.

Two traps:

- Never pass a `Timestamp` to `date.fromisoformat()` (raises `TypeError`,
  escapes `except ValueError`, becomes a 500) and never rely on
  `str(timestamp)` (`"2026-10-12 00:00:00"` does not parse: rows would be
  silently dropped).
- `dtype=str` in `read_excel` is not a fix: it breaks numeric columns and
  `is_through` (`bool("0")` is `True`).

## Malformed cells

- Non-numeric price cells (after stripping spaces/`$`, e.g. `1,500` or
  plain garbage) are reported per cell in the warnings (sheet, row and
  column) and count as a missing price; commas are not normalized (no
  thousands/decimal guessing). The row is skipped with the usual
  no-price warning when every price is missing.
- `is_through` accepts `0`/`1`/`true`/`false` (including as strings);
  other values are reported per cell and default to `true`.
- Currency codes not matching `^[A-ZА-Я]{2,4}$` after uppercasing are
  reported per cell.
- Invalid container condition values are reported as
  «Неверные условия поставки: '`value`'» naming the offending value;
  the row is skipped.
- Rows whose validity starts after it ends, and rows referencing an
  unknown dropp-off point, are reported by row (the route is still
  loaded; in the dropp-off case without a dropp-off point).
- Missing required columns (points, company, validity) are treated as
  empty: affected rows drop with missing-data warnings. Completely empty
  terminal/dropp-off columns (which `read_excel` types as float) are
  handled the same way, and an empty SEA/RAIL sheet does not break the
  terminal merge.
- A dropp row without conversion percents defaults to `0` instead of
  inserting `NULL` into the NOT NULL column after routes were committed.

## Reimport (upsert)

Re-importing a sheet updates rows that already exist in the database
instead of skipping them. Identity: points by city, containers by
size/weights, services by internal name, routes by the full fingerprint
(company, points, dropp-off point, validity, container terms and
`is_through`), drop-offs by points/company/container/validity. For
routes, the price and service sets of the sheet row replace the stored
sets wholesale (a price absent from the row is deleted); comment and
timetable are updated. Synonym variants are unioned. The response
reports `routesInsertedCount` (new routes) and `routesUpdatedCount`
(matched routes updated in place). Deletions are never propagated: a
row removed from the sheet stays in the database.

## Currencies in the loader

Currency codes are stored UPPERCASE; the loader normalizes at write time
(`entrypoints/admin/service/routes_loading/detail/uploader.py`):

- Route prices: stripped and uppercased; empty defaults to `USD` for SEA
  and `РУБ` for RAIL/TRUCK.
- Service prices: uppercased; a missing or blank currency stays
  unknown (no invented default), and an empty price loads as unknown
  instead of dropping the service.
- Drop-off currency is hardcoded `USD` (never read from the sheet).

## Service VAT flags

Service price columns may carry an optional `<service>_vat` companion
in the fields config (`1`/`да` = VAT included, `0`/`нет` = not
included, absent column or value = unknown). The flag is stored on
`service_prices.vat_included` and only gates analogue estimation (see
the route-calculation doc); it does not change any price.

## Container price columns

Route prices are loaded through the `container_price_columns` mapping in
the uploader fields config: each entry names a leg (`sea`/`rail`/`truck`),
the fields-config keys for the price and currency sheet columns, the
container `(size, type, weight_from, weight_to)` the price belongs to, and
the default currency used when the currency cell is empty. The seeded
defaults cover the current ten price columns (SEA 20DC/40DC/40HC, RAIL
20DC in both weight buckets plus 40DC/40HC, TRUCK 20DC/40DC/40HC).
The 40DC keys (`sea_40dc`, `rail_40dc`, `truck_40dc` and their currency
companions) default to empty, which disables those columns entirely;
configure a header in the `data-import:uploader-fields-config` setting
(either the price-field key or the mapping entry) to load that column.
When a key is empty, or a configured sheet lacks the column, no 40DC
prices are loaded and 40DC requests use the HC fallback described in the
route-calculation doc. Invalid values in present price/currency columns
are reported per cell like the other legs. A SEA 20DC price also prices
the 20DC 24-28t bucket, as before.

## Synonyms sheet

The same import can load point synonyms from a single worksheet; format,
validation, and upsert rules are in
[`../point-synonyms.md`](../point-synonyms.md). In short: "optional" means
unset only; a configured-but-missing sheet fails the whole import with
503, and invalid rows surface as `InvalidSynonymRow` warnings with sheet
row numbers.

## Containers sheet

The same import can load container catalog rows from an optional
worksheet named by `DEFAULT_CONTAINERS_WS` (env) or the
`containers_ws_name` endpoint parameter. Unset means the sheet is
skipped; set-but-missing fails the whole import with 503, like the
required sheets. The sheet has fixed headers
`size, type, weight_from, weight_to, name`. Blank rows are skipped;
a row is invalid when `size` is not a positive integer, `type` (after
strip/upper) is not a 1-6 character alphanumeric suffix, a weight is
not numeric or `weight_from > weight_to`, `name` is empty or longer
than 30 characters, or the uid `(size, type, weight_from, weight_to)`
repeats within the sheet (the first row wins). Invalid rows surface
as `InvalidContainerRow` warnings with sheet row numbers.

Required catalog containers are derived on every import from the
container price column mapping, the `services_with_container`
bindings, and the drop-off containers; there is no separate
hardcoded standard list. Sheet rows are catalog only: they create or
rename container entries and never create prices. They are loaded
first and stay authoritative for their uid; only required containers
still missing afterwards are created with a synthesized name
(`20DC≤24t` when `weight_from` is 0, otherwise `20DC 24-28t`), which
reproduces the previous standard names byte-for-byte. Containers
absent from the mapping, the bindings, the drop-off, and the sheet
are never deleted.
