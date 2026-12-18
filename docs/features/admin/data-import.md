# Admin Data Import

Importing routes (and point synonyms) from Google Sheets or an uploaded
XLSX: `POST /admin/api/data/update-from-gsheets*` in
`entrypoints/admin/api/routes_loading.py`. Pipeline in
`services/routes_loading/`: `processor.py` (dataframe cleanup, defaults,
point/service sheets), `detail/uploader.py` (ORM creation:
`create_route`, `create_route_service`, `create_dropp`, `load_synonyms`),
`detail/helpers.py` (date/number helpers), `errors_parser.py` (warning
rendering).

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

## Currencies in the loader

Currency codes are stored UPPERCASE; the loader normalizes at write time
(`entrypoints/admin/service/routes_loading/detail/uploader.py`):

- Route prices: stripped and uppercased; empty defaults to `USD` for SEA
  and `РУБ` for RAIL/TRUCK.
- Service prices: uppercased; a missing currency stays unknown (no
  invented default), and an empty price loads as unknown instead of
  dropping the service.
- Drop-off currency is hardcoded `USD` (never read from the sheet).

## Service VAT flags

Service price columns may carry an optional `<service>_vat` companion
in the fields config (`1`/`да` = VAT included, `0`/`нет` = not
included, absent column or value = unknown). The flag is stored on
`service_prices.vat_included` and only gates analogue estimation (see
the route-calculation doc); it does not change any price.

## 40DC prices

Routes sheets may carry optional 40DC price columns (`sea_40dc`,
`rail_40dc`, `truck_40dc`, plus their `*_currency` companions in the
fields config). When the config names no such columns, or a sheet lacks
them, no 40DC prices are loaded and 40DC requests use the HC fallback
described in the route-calculation doc.

## Synonyms sheet

The same import can load point synonyms from a single worksheet; format,
validation, and upsert rules are in
[`../point-synonyms.md`](../point-synonyms.md). In short: "optional" means
unset only; a configured-but-missing sheet fails the whole import with
503, and invalid rows surface as `InvalidSynonymRow` warnings with sheet
row numbers.
