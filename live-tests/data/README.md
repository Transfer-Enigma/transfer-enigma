# Import Fixtures (XLSX)

Generated workbooks for live import tests
(`POST /admin/api/data/update-from-gsheets` with a file upload, and the
admin UI import). Regenerate with the backend venv, which provides
openpyxl:

```bash
Python/.venv/bin/python live-tests/data/generate_test_data.py
```

Every workbook contains all seven sheets the endpoint downloads
(`SEA`, `RAIL`, `TRUCK`, `DROPP`, `POINTS`, `SERVICES`, `SYNONYMS`)
plus the optional `CONTAINERS` sheet, which the endpoint reads only
when `containers_ws_name` is passed; unused sheets carry only a header
row. Headers mirror
`DEFAULT_UPLOADER_FIELDS_CONFIG`
(`Python/apps/shared/models/upoader_fields_config.py`) exactly. Point
names are `Xlsx Alpha/Beta/Gamma/Delta/Oldport/Newport/Fold One/Fold Two`
plus terminal variants; companies are `XLSXSEA`, `XLSXRAIL`,
`XLSXTRUCK`, `XLSXEDGE`, `XLSXWARN`, `XLSXFATAL`. Re-importing a file is
safe: routes dedupe by fingerprint, points merge by city.

## Scenario matrix

| File | Expected outcome |
|---|---|
| `01-basic.xlsx` | `200`, no warnings. 12 routes in DB (13 rows, one exact duplicate deduped), 10 points (7 + `Gamma (TERMSEA)`, `Alpha (TERMRAIL)`, `Alpha (TERMDROP)`; `Oldport` renamed to `Newport` by LOAD synonyms in both languages), 8 services (`Включение` 1/2/empty mapping, duplicate and nameless rows handled), 6 dropp rows, 7 synonyms (LOAD/SEARCH/SEARCH_MERGE, merged duplicate rows, origin-only row). Covers SEA/RAIL/TRUCK price columns, guard services per container, service prices, terminals, explicit/default container terms, `is_through` 0/1/empty, lowercase currencies. Its `CONTAINERS` sheet carries the four standard containers plus a custom `20DC` 28-32t row (`Xlsx Custom 20DC`), loaded only when the import passes `containers_ws_name=CONTAINERS`. |
| `02-dates-and-prices.xlsx` | `200` with warnings only for the invalid-date rows and the zero-price row. Date formats: ISO, `DD.MM.YYYY`, `DD-Mon-YY`, `DD.Mon` (current year), Excel datetime with time cut; invalid (`не дата`), empty and numeric-serial dates dropped; inverted validity kept (never matches a calculation), same-day validity kept. Prices: `"1 500"`, `"$1500"`, `"2 000 $"`, `-`/`/` as no price, `0` treated as no price, negative price kept. Conversion: `5`, `0.05` -> `5.0`, `"7%"`. Empty SEA currency stores `USD` (the loader defaults SEA currencies to `USD`, other legs to `РУБ`). |
| `03-warnings.xlsx` | `200` (`load_on_warnings` default) with only the two control routes and one control dropp inserted. Warnings: missing start/end/company, unknown points (sea + dropp), no prices (`-`/`/` and empty rail prices), invalid enum values (`XXX` owner, `ZZZ` transfer/shipment), invalid rail date, 8 invalid synonym rows (brackets, script/language mismatch both ways, bad lang/mode, empty origin/lang) against 1 valid. Unknown `dropp_off_point` silently becomes `None`. Duplicate point rows deduped. |
| `04-points-nan.xlsx` | `400` (`PointsWithNanException`): a POINTS row with an empty country. Nothing is inserted. |
| `05-price-comma.xlsx` | `200`, inserted `0`: price `"1,500"` is not numeric after cleanup (spaces/`$` removed, comma kept), so it counts as no price; the row is skipped with a no-price warning and a per-cell invalid-price warning (sheet, row, column). |
| `06-missing-column.xlsx` | `200`, inserted `0`: SEA sheet without the `Линия` column. Missing required columns are treated as empty, so every SEA row is dropped with a missing-columns warning instead of crashing. |
| `07-empty-columns.xlsx` | `200`, inserted `1`: every `Терминал`/`Точка сдачи дроппа` cell empty. `read_excel` yields float columns on the XLSX path; processing treats them as empty strings (no terminal point is created). The other fixtures also keep at least one string in both columns per sheet. |
| `08-dropp-conversion.xlsx` | `200`, inserted `2`: dropp row without conversion percents defaults to `0` (both 20-foot containers, 2 dropp rows) instead of inserting `NULL` into the NOT NULL column after the routes were already committed. |
| `09-empty-rail.xlsx` | `200`, inserted `1`: header-only RAIL sheet. The terminal merge tolerates the missing RAIL slice; the SEA control route is inserted. |

## Cleanup notes for live tests

Delete, in order: route segments and dropp rows of the fixture
companies, the fixture points (`Xlsx *` cities and their terminal
variants), and the fixture synonyms (by origin). Leave companies,
services and containers in place: service internal names (`DOC`,
`Охрана`, ...) and the standard containers are shared with real data
and the importer merges them by key. The one exception is the custom
`Xlsx Custom 20DC` container from the `01-basic.xlsx` CONTAINERS sheet:
it is fixture-only and unused by any price, so tests delete it.
