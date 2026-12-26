"""Generate XLSX import fixtures for the live-tests.

Run with the backend venv (openpyxl is available there):

    Python/.venv/bin/python live-tests/data/generate_test_data.py

Every workbook carries all seven sheets the import endpoint downloads
(SEA, RAIL, TRUCK, DROPP, POINTS, SERVICES, SYNONYMS) plus the optional
CONTAINERS sheet, which the endpoint reads only when containers_ws_name
is passed; unused sheets contain only a header row. Headers mirror
DEFAULT_UPLOADER_FIELDS_CONFIG
in Python/apps/shared/models/upoader_fields_config.py exactly. The
scenario matrix lives in README.md next to this file.
"""

import datetime
from pathlib import Path
from typing import Any

from openpyxl import Workbook

CellValue = str | int | float | datetime.date | datetime.datetime | None
Row = dict[str, CellValue]
SheetSpec = tuple[list[str], list[list[CellValue]]]

DATA_DIR = Path(__file__).resolve().parent

ALPHA = ("Xlsx Alpha", "Xland", "Икс Альфа", "Икссия")
BETA = ("Xlsx Beta", "Yland", "Икс Бета", "Игрия")
GAMMA = ("Xlsx Gamma", "Zland", "Икс Гамма", "Зия")
DELTA = ("Xlsx Delta", "Xland", "Икс Дельта", "Икссия")
OLDPORT = ("Xlsx Oldport", "Xland", "Икс Старыйпорт", "Икссия")
FOLD_ONE = ("Xlsx Fold One", "Xland", "Икс Фолд Раз", "Икссия")
FOLD_TWO = ("Xlsx Fold Two", "Yland", "Икс Фолд Два", "Игрия")
ALL_POINTS = [ALPHA, BETA, GAMMA, DELTA, OLDPORT, FOLD_ONE, FOLD_TWO]

BASE_FIELDS: list[tuple[str, str]] = [
    ("start", "Пункт отправления"),
    ("end", "Пункт прибытия"),
    ("dropp_off", "Точка сдачи дроппа"),
    ("company", "Линия"),
    ("eff_from", "Валидность (Начало)"),
    ("eff_to", "Валидность (Конец)"),
    ("owner", "Условия по Контейнеру "),
    ("transfer", "Условия перевозки"),
    ("shipment", "Условия поставки"),
    ("comment", "Комментарии"),
    ("timetable", "Расписание"),
    ("is_through", "Сквозной маршрут (1 - да, 0 - нет)"),
    ("terminal", "Терминал"),
    ("conversion", "Конвертация в Руб,%"),
]
SEA_PRICE_FIELDS: list[tuple[str, str]] = [
    ("sea20", "20DC"), ("sea20_cur", "1с"), ("sea40", "40HC"), ("sea40_cur", "2с"),
]
RAIL_PRICE_FIELDS: list[tuple[str, str]] = [
    ("rail20_24", "20dv<24т цена"), ("rail20_24_cur", "1с"),
    ("rail20_28", "20dv<28т цена"), ("rail20_28_cur", "2с"),
    ("rail40", "40hc цена"), ("rail40_cur", "3с"),
]
TRUCK_PRICE_FIELDS: list[tuple[str, str]] = [
    ("truck20", "20DC"), ("truck20_cur", "1с"), ("truck40", "40HC"), ("truck40_cur", "2с"),
]
DROPP_PRICE_FIELDS: list[tuple[str, str]] = [
    ("drop20", "DROPP OFF 20, USD"), ("drop40", "DROPP OFF 40, USD"),
]
SERVICE_FIELDS: list[tuple[str, str]] = [
    ("exp", "Экспедирование Линии"), ("exp_cur", "10c"),
    ("decr", "Раскредитация"), ("decr_cur", "12c"),
    ("dthc", "DTHC"), ("dthc_cur", "3с"),
    ("docs", "DOC"), ("docs_cur", "dc"),
    ("release", "Релиз"), ("release_cur", "rc"),
    ("tao", "ТЭО"), ("tao_cur", "tc"),
    ("prr", "ПРР"), ("prr_cur", "pc"),
]
# RAIL shares the "3с" currency column between 40HC and DTHC, so DTHC is
# left out of rail sheets instead of duplicating the header.
RAIL_SERVICE_FIELDS: list[tuple[str, str]] = [
    field for field in SERVICE_FIELDS if field[0] not in ("dthc", "dthc_cur")
]
GUARD_FIELDS: list[tuple[str, str]] = [
    ("guard24", "Охрана # 20dv<24т цена"), ("guard24_cur", "4с"),
    ("guard28", "Охрана # 20dv<28т цена"), ("guard28_cur", "5с"),
    ("guard40", "Охрана # 40hc цена"), ("guard40_cur", "6с"),
]

POINTS_HEADERS = ["city", "country", "RU_city", "RU_country"]
SERVICES_HEADERS = ["Столбец", "Название", "Короткое описание", "Включение"]
SYNONYMS_HEADERS = ["origin", "lang", "type", "variant1", "variant2", "variant3"]
CONTAINERS_HEADERS = ["size", "type", "weight_from", "weight_to", "name"]
# The custom row exists so the API test can prove the optional CONTAINERS
# sheet was applied; its 28-32t range overlaps no price bucket.
CUSTOM_CONTAINER_ROW: list[CellValue] = [20, "HC", 28, 32, "Xlsx Custom 20HC"]


def _sheet(fields: list[tuple[str, str]], rows: list[Row]) -> SheetSpec:
    headers = [header for _key, header in fields]
    data = [[row.get(key) for key, _header in fields] for row in rows]
    return headers, data


def _raw_sheet(headers: list[str], rows: list[list[CellValue]]) -> SheetSpec:
    return list(headers), [list(row) for row in rows]


def _points_sheet(points: list[tuple[str, str, str, str]]) -> SheetSpec:
    return _raw_sheet(POINTS_HEADERS, [list(point) for point in points])


def _base_row(**overrides: CellValue) -> Row:
    row: Row = {
        "start": None, "end": None, "dropp_off": None, "company": None,
        "eff_from": "2030-01-01", "eff_to": "2030-12-31",
        "owner": None, "transfer": None, "shipment": None,
        "comment": None, "timetable": None, "is_through": None,
        "terminal": None, "conversion": None,
    }
    row.update(overrides)
    return row


def _basic_services() -> SheetSpec:
    return _raw_sheet(SERVICES_HEADERS, [
        ["Охрана", "Xlsx Guard", "Guard service", 1],
        ["Экспедирование Линии", "Xlsx Expedition", "Expedition service", 2],
        ["Раскредитация", "Xlsx Decredit", "Decredit service", None],
        ["DTHC", "Xlsx DTHC", "DTHC service", 1],
        ["DOC", "Xlsx Docs", "Docs service", 2],
        ["Релиз", "Xlsx Release", "Release service", 1],
        ["ТЭО", "Xlsx TEO", "TEO service", None],
        ["ПРР", "Xlsx PRR", "PRR service", 1],
        ["Охрана", "Xlsx Guard", "Guard service", 1],
        ["DOC", None, "Row without a name is dropped", 1],
    ])


def _mini_services() -> SheetSpec:
    return _raw_sheet(SERVICES_HEADERS, [
        ["DOC", "Xlsx Docs", "Docs service", 1],
        ["Охрана", "Xlsx Guard", "Guard service", 1],
    ])


def _empty_synonyms() -> SheetSpec:
    return _raw_sheet(SYNONYMS_HEADERS, [])


def _empty_containers() -> SheetSpec:
    return _raw_sheet(CONTAINERS_HEADERS, [])


def _containers_sheet() -> SheetSpec:
    return _raw_sheet(CONTAINERS_HEADERS, [
        [20, "DC", 0, 24, "20DC≤24t"],
        [20, "DC", 24, 28, "20DC 24-28t"],
        [40, "DC", 0, 28, "40DC≤28t"],
        [40, "HC", 0, 28, "40HC≤28t"],
        CUSTOM_CONTAINER_ROW,
    ])


def build_basic() -> dict[str, SheetSpec]:
    sea_rows = [
        _base_row(start="Xlsx Alpha", end="Xlsx Beta", company="XLSXSEA",
                  sea20=1000, sea20_cur="usd", dthc=50, dthc_cur="usd", docs=10,
                  conversion="5%", is_through=1, comment="basic-sea-20", timetable="daily"),
        _base_row(start="Xlsx Alpha", end="Xlsx Gamma", company="XLSXSEA",
                  sea40=2000, sea40_cur="EUR", owner="SOC", transfer="FIFO", shipment="FOB",
                  eff_from="01.01.2030", eff_to="31.12.2030", is_through=0),
        _base_row(start="Xlsx Beta", end="Xlsx Gamma", company="XLSXSEA",
                  sea20=1100, sea20_cur="usd", sea40=2100, sea40_cur=None,
                  exp=70, exp_cur="eur", release=5, conversion=0.05,
                  dropp_off="Xlsx Gamma", terminal="TERMSEA",
                  eff_from=datetime.datetime(2030, 1, 1), eff_to=datetime.datetime(2030, 12, 31),
                  is_through=1),
        _base_row(start="Xlsx Oldport", end="Xlsx Beta", company="XLSXSEA", sea20=900, sea20_cur="USD"),
        _base_row(start="Xlsx Fold Two", end="Xlsx Beta", company="XLSXSEA", sea20=800, sea20_cur="USD"),
        _base_row(start="Xlsx Alpha", end="Xlsx Beta", company="XLSXSEA",
                  sea20=1000, sea20_cur="usd", dthc=50, dthc_cur="usd", docs=10,
                  conversion="5%", is_through=1, comment="basic-sea-20", timetable="daily"),
        _base_row(start="Xlsx Alpha", end="Xlsx Delta", company="XLSXSEA",
                  sea20=1200, sea20_cur="USD", sea40=2200, sea40_cur="USD",
                  dropp_off="Xlsx Gamma", owner="COC", transfer="LIFO", shipment="FCA", is_through=1),
    ]
    rail_rows = [
        _base_row(start="Xlsx Gamma", end="Xlsx Alpha", company="XLSXRAIL",
                  rail20_24=3000, rail20_24_cur="руб", guard24=100, guard24_cur="руб",
                  dropp_off="Xlsx Alpha", is_through=1),
        _base_row(start="Xlsx Gamma", end="Xlsx Beta", company="XLSXRAIL",
                  rail20_28=3200, rail20_28_cur=None, guard28=110, is_through=1),
        _base_row(start="Xlsx Alpha", end="Xlsx Beta", company="XLSXRAIL",
                  rail40=4500, rail40_cur="RUB", guard40=120, docs=15,
                  terminal="TERMRAIL", eff_from="01-Jan-29", eff_to="31-Dec-29", is_through=1),
        _base_row(start="Xlsx Beta", end="Xlsx Delta", company="XLSXRAIL",
                  rail20_24=3100, rail20_24_cur="руб", rail20_28=3300, rail20_28_cur="RUB",
                  rail40=4600, rail40_cur="eur", is_through=None),
    ]
    truck_rows = [
        _base_row(start="Xlsx Alpha", end="Xlsx Delta", company="XLSXTRUCK",
                  truck20=500, truck20_cur="руб", terminal="TRUCKTERM", is_through=1),
        _base_row(start="Xlsx Delta", end="Xlsx Beta", company="XLSXTRUCK",
                  truck40=800, truck40_cur="RUB", dropp_off="Xlsx Delta", is_through=1),
    ]
    dropp_rows = [
        _base_row(start="Xlsx Alpha", end="Xlsx Beta", company="XLSXSEA",
                  drop20=50, terminal="TERMDROP", owner="SOC", conversion=0),
        _base_row(start="Xlsx Beta", end="Xlsx Gamma", company="XLSXSEA",
                  drop40=90, conversion="3%", dropp_off="Xlsx Gamma"),
        _base_row(start="Xlsx Gamma", end="Xlsx Delta", company="XLSXSEA",
                  drop20=60, drop40=95, owner=None, conversion=0),
    ]
    synonyms = _raw_sheet(SYNONYMS_HEADERS, [
        ["Xlsx Newport", "EN", "LOAD", "Xlsx Oldport", None, None],
        ["Икс Новыйпорт", "RU", "LOAD", "Икс Старыйпорт", None, None],
        ["Xlsx Fold One", "EN", "SEARCH_MERGE", "Xlsx Fold Two", None, None],
        ["Xlsx Alpha", "EN", "SEARCH", "Xlsx Alpha Town", None, None],
        ["Икс Бета", "RU", "SEARCH", "Икс Бета Город", None, None],
        ["Xlsx Gamma", "EN", "SEARCH", None, None, None],
        ["Xlsx Beta", "EN", "SEARCH", "Xlsx Beta Town", None, None],
        ["Xlsx Beta", "EN", "SEARCH", "Xlsx Beta Port", None, None],
        [None, None, None, None, None, None],
    ])
    return {
        "SEA": _sheet(BASE_FIELDS + SEA_PRICE_FIELDS + SERVICE_FIELDS, sea_rows),
        "RAIL": _sheet(BASE_FIELDS + RAIL_PRICE_FIELDS + GUARD_FIELDS + RAIL_SERVICE_FIELDS, rail_rows),
        "TRUCK": _sheet(BASE_FIELDS + TRUCK_PRICE_FIELDS + SERVICE_FIELDS, truck_rows),
        "DROPP": _sheet(BASE_FIELDS + DROPP_PRICE_FIELDS, dropp_rows),
        "POINTS": _points_sheet(ALL_POINTS),
        "SERVICES": _basic_services(),
        "SYNONYMS": synonyms,
        "CONTAINERS": _containers_sheet(),
    }


def build_dates_and_prices() -> dict[str, SheetSpec]:
    def sea(**overrides: CellValue) -> Row:
        return _base_row(company="XLSXEDGE", **overrides)

    sea_rows = [
        sea(start="Xlsx Alpha", end="Xlsx Beta", sea20="1 500", sea20_cur="USD", terminal="EDGETERM"),
        sea(start="Xlsx Alpha", end="Xlsx Gamma", sea20="$1500", sea20_cur="USD",
            dropp_off="Xlsx Gamma", eff_from="01.01.2030", eff_to="31.12.2030"),
        sea(start="Xlsx Beta", end="Xlsx Gamma", sea20=1500, sea20_cur="eur",
            eff_from="01-Jan-29", eff_to="31-Dec-29", conversion=5),
        sea(start="Xlsx Beta", end="Xlsx Delta", sea20="-", sea40=1600, sea40_cur="USD",
            eff_from="18.дек", eff_to="31.дек"),
        sea(start="Xlsx Gamma", end="Xlsx Alpha", sea20="/", sea40=1700, sea40_cur="USD",
            eff_from=datetime.datetime(2030, 6, 15, 12, 30), eff_to=datetime.datetime(2030, 6, 15, 23, 59)),
        sea(start="Xlsx Gamma", end="Xlsx Beta", sea20=1000, sea20_cur="USD",
            eff_from="не дата", eff_to="2030-12-31"),
        sea(start="Xlsx Delta", end="Xlsx Alpha", sea20=1000, sea20_cur="USD",
            eff_from=None, eff_to="2030-12-31"),
        sea(start="Xlsx Delta", end="Xlsx Beta", sea20=1000, sea20_cur="USD",
            eff_from=45000, eff_to="2030-12-31"),
        sea(start="Xlsx Alpha", end="Xlsx Beta", sea20=1000, sea20_cur="USD",
            eff_from="2030-12-31", eff_to="2030-01-01"),
        sea(start="Xlsx Beta", end="Xlsx Gamma", sea20=1000, sea20_cur="USD",
            eff_from="2030-06-15", eff_to="2030-06-15"),
        sea(start="Xlsx Gamma", end="Xlsx Delta", sea20=1000, sea20_cur="USD", conversion=0.05),
        sea(start="Xlsx Delta", end="Xlsx Gamma", sea20="2 000 $", sea20_cur="USD", conversion="7%"),
        sea(start="Xlsx Alpha", end="Xlsx Delta", sea20=1000, sea20_cur="USD", is_through=0),
        sea(start="Xlsx Beta", end="Xlsx Alpha", sea20=1000, sea20_cur="USD", is_through=1),
        sea(start="Xlsx Delta", end="Xlsx Gamma", sea20=1000, sea20_cur="USD",
            eff_from="2031-01-01", eff_to="2031-12-31", is_through=None),
        sea(start="Xlsx Alpha", end="Xlsx Beta", sea20=1700, sea20_cur=None,
            eff_from="2031-01-01", eff_to="2031-12-31"),
        sea(start="Xlsx Beta", end="Xlsx Delta", sea20=0, sea40=0,
            eff_from="2031-01-01", eff_to="2031-12-31"),
        sea(start="Xlsx Gamma", end="Xlsx Alpha", sea20=-100, sea20_cur="USD",
            eff_from="2031-01-01", eff_to="2031-12-31"),
    ]
    rail_rows = [
        _base_row(start="Xlsx Gamma", end="Xlsx Alpha", company="XLSXEDGE",
                  rail40=1000, rail40_cur="RUB", terminal="EDGERAILTERM", dropp_off="Xlsx Beta"),
    ]
    dropp_rows = [
        _base_row(start="Xlsx Alpha", end="Xlsx Beta", company="XLSXEDGE",
                  drop20=10, terminal="EDGEDROPTERM", dropp_off="Xlsx Beta", conversion=0),
    ]
    return {
        "SEA": _sheet(BASE_FIELDS + SEA_PRICE_FIELDS + SERVICE_FIELDS, sea_rows),
        "RAIL": _sheet(BASE_FIELDS + RAIL_PRICE_FIELDS + GUARD_FIELDS + RAIL_SERVICE_FIELDS, rail_rows),
        "TRUCK": _sheet(BASE_FIELDS + TRUCK_PRICE_FIELDS + SERVICE_FIELDS, []),
        "DROPP": _sheet(BASE_FIELDS + DROPP_PRICE_FIELDS, dropp_rows),
        "POINTS": _points_sheet(ALL_POINTS),
        "SERVICES": _mini_services(),
        "SYNONYMS": _empty_synonyms(),
        "CONTAINERS": _empty_containers(),
    }


def build_warnings() -> dict[str, SheetSpec]:
    def sea(**overrides: CellValue) -> Row:
        overrides.setdefault("company", "XLSXWARN")
        return _base_row(**overrides)

    sea_rows = [
        sea(start=None, end="Xlsx Beta", sea20=1000),
        sea(start="Xlsx Alpha", end=None, sea20=1000),
        sea(start="Xlsx Alpha", end="Xlsx Beta", sea20=1000, company=None),
        sea(start="Xlsx Nowhere", end="Xlsx Beta", sea20=1000),
        sea(start="Xlsx Alpha", end="Xlsx Nowhere", sea20=1000),
        sea(start="Xlsx Beta", end="Xlsx Gamma", sea20="-", sea40="/"),
        sea(start="Xlsx Gamma", end="Xlsx Delta", sea20=1000, owner="XXX"),
        sea(start="Xlsx Delta", end="Xlsx Alpha", sea20=1000, transfer="ZZZ"),
        sea(start="Xlsx Alpha", end="Xlsx Delta", sea20=1000, shipment="ZZZ"),
        sea(start="Xlsx Beta", end="Xlsx Delta", sea20=1000, dropp_off="Xlsx Nowhere Port",
            eff_from="2031-01-01", eff_to="2031-12-31"),
        sea(start="Xlsx Alpha", end="Xlsx Gamma", sea20=1000, terminal="WARNTERM",
            eff_from="2032-01-01", eff_to="2032-12-31"),
    ]
    rail_rows = [
        _base_row(start="Xlsx Gamma", end="Xlsx Alpha", company="XLSXWARN",
                  rail40=1000, eff_from="2026/13/40", eff_to="2030-12-31", terminal="WARNRAIL"),
        _base_row(start="Xlsx Alpha", end="Xlsx Beta", company="XLSXWARN", rail40=None,
                  dropp_off="Xlsx Beta", terminal="WARNRAIL2"),
    ]
    dropp_rows = [
        _base_row(start="Xlsx Nowhere", end="Xlsx Beta", company="XLSXWARN", drop20=10, conversion=0),
        _base_row(start="Xlsx Alpha", end="Xlsx Beta", company="XLSXWARN", drop20=None, drop40=None,
                  conversion=0),
        _base_row(start="Xlsx Beta", end="Xlsx Gamma", company=None, drop20=10, conversion=0),
        _base_row(start="Xlsx Gamma", end="Xlsx Delta", company="XLSXWARN", drop20=20,
                  terminal="WANDROP", dropp_off="Xlsx Delta", conversion=0,
                  eff_from="2032-01-01", eff_to="2032-12-31"),
    ]
    points = [ALPHA, BETA, GAMMA, DELTA, ALPHA,
              ("Xlsx Alpha", "Otherland", "Икс Альфа", "Другая")]
    synonyms = _raw_sheet(SYNONYMS_HEADERS, [
        ["Xlsx Alpha", "EN", "SEARCH", "Xlsx Alpha Town2", None, None],
        ["Xlsx (Beta)", "EN", "SEARCH", "Xlsx Beta Town", None, None],
        ["Икс Бета", "EN", "SEARCH", "Xlsx Beta Town", None, None],
        ["Xlsx Beta", "RU", "SEARCH", "Икс Бета", None, None],
        ["Xlsx Beta", "DE", "SEARCH", "Xlsx Beta Town", None, None],
        ["Xlsx Beta", "EN", "FOO", "Xlsx Beta Town", None, None],
        ["Xlsx Gamma", "EN", "SEARCH", "Xlsx (Gamma) Town", None, None],
        [None, "EN", "SEARCH", "Xlsx Beta Town", None, None],
        ["Xlsx Delta", None, "SEARCH", "Xlsx Delta Town", None, None],
    ])
    return {
        "SEA": _sheet(BASE_FIELDS + SEA_PRICE_FIELDS + SERVICE_FIELDS, sea_rows),
        "RAIL": _sheet(BASE_FIELDS + RAIL_PRICE_FIELDS + GUARD_FIELDS + RAIL_SERVICE_FIELDS, rail_rows),
        "TRUCK": _sheet(BASE_FIELDS + TRUCK_PRICE_FIELDS + SERVICE_FIELDS, []),
        "DROPP": _sheet(BASE_FIELDS + DROPP_PRICE_FIELDS, dropp_rows),
        "POINTS": _points_sheet(points),
        "SERVICES": _mini_services(),
        "SYNONYMS": synonyms,
        "CONTAINERS": _empty_containers(),
    }


def _headers_only_workbook(points: list[tuple[str, str, str, str]]) -> dict[str, SheetSpec]:
    return {
        "SEA": _sheet(BASE_FIELDS + SEA_PRICE_FIELDS + SERVICE_FIELDS, []),
        "RAIL": _sheet(BASE_FIELDS + RAIL_PRICE_FIELDS + GUARD_FIELDS + RAIL_SERVICE_FIELDS, []),
        "TRUCK": _sheet(BASE_FIELDS + TRUCK_PRICE_FIELDS + SERVICE_FIELDS, []),
        "DROPP": _sheet(BASE_FIELDS + DROPP_PRICE_FIELDS, []),
        "POINTS": _points_sheet(points),
        "SERVICES": _raw_sheet(SERVICES_HEADERS, []),
        "SYNONYMS": _empty_synonyms(),
        "CONTAINERS": _empty_containers(),
    }


def build_points_nan() -> dict[str, SheetSpec]:
    workbook = _headers_only_workbook([
        ALPHA,
        ("Xlsx Beta", None, "Икс Бета", "Игрия"),  # type: ignore[list-item]
    ])
    return workbook


def build_price_comma() -> dict[str, SheetSpec]:
    workbook = _headers_only_workbook([ALPHA, BETA])
    row = _base_row(start="Xlsx Alpha", end="Xlsx Beta", company="XLSXFATAL",
                    sea20="1,500", sea20_cur="USD", terminal="FATALTERM", dropp_off="Xlsx Beta")
    workbook["SEA"] = _sheet(BASE_FIELDS + SEA_PRICE_FIELDS + SERVICE_FIELDS, [row])
    return workbook


def build_missing_column() -> dict[str, SheetSpec]:
    workbook = _headers_only_workbook([ALPHA, BETA])
    fields = [(key, header) for key, header in BASE_FIELDS + SEA_PRICE_FIELDS + SERVICE_FIELDS
              if key != "company"]
    row = _base_row(start="Xlsx Alpha", end="Xlsx Beta", sea20=1000, sea20_cur="USD")
    workbook["SEA"] = _sheet(fields, [row])
    return workbook


def build_empty_columns() -> dict[str, SheetSpec]:
    # Every terminal/dropp_off cell empty: read_excel yields float columns;
    # processing must still treat them as empty strings.
    workbook = _headers_only_workbook([ALPHA, BETA])
    row = _base_row(start="Xlsx Alpha", end="Xlsx Beta", company="XLSXFATAL",
                    sea20=1000, sea20_cur="USD")
    workbook["SEA"] = _sheet(BASE_FIELDS + SEA_PRICE_FIELDS + SERVICE_FIELDS, [row])
    return workbook


def build_dropp_conversion() -> dict[str, SheetSpec]:
    # Dropp row without conversion percents: must default to 0 instead of
    # inserting NULL into the NOT NULL column.
    workbook = _headers_only_workbook([ALPHA, BETA, GAMMA])
    sea_row = _base_row(start="Xlsx Alpha", end="Xlsx Beta", company="XLSXFATAL",
                        sea20=1000, sea20_cur="USD", terminal="FATAL8TERM", dropp_off="Xlsx Beta")
    workbook["SEA"] = _sheet(BASE_FIELDS + SEA_PRICE_FIELDS + SERVICE_FIELDS, [sea_row])
    rail_row = _base_row(start="Xlsx Beta", end="Xlsx Gamma", company="XLSXFATAL",
                         rail40=1000, rail40_cur="RUB", terminal="FATAL8RAIL", dropp_off="Xlsx Gamma")
    workbook["RAIL"] = _sheet(
        BASE_FIELDS + RAIL_PRICE_FIELDS + GUARD_FIELDS + RAIL_SERVICE_FIELDS, [rail_row])
    dropp_row = _base_row(start="Xlsx Alpha", end="Xlsx Beta", company="XLSXFATAL",
                          drop20=10, terminal="FATAL8DROP", dropp_off="Xlsx Beta", conversion=None)
    workbook["DROPP"] = _sheet(BASE_FIELDS + DROPP_PRICE_FIELDS, [dropp_row])
    workbook["POINTS"] = _points_sheet([ALPHA, BETA, GAMMA])
    return workbook


def build_empty_rail() -> dict[str, SheetSpec]:
    # Header-only RAIL sheet: the terminal merge must tolerate the missing
    # RAIL slice instead of raising KeyError.
    workbook = _headers_only_workbook([ALPHA, BETA])
    sea_row = _base_row(start="Xlsx Alpha", end="Xlsx Beta", company="XLSXFATAL",
                        sea20=1000, sea20_cur="USD", terminal="FATAL9TERM", dropp_off="Xlsx Beta")
    workbook["SEA"] = _sheet(BASE_FIELDS + SEA_PRICE_FIELDS + SERVICE_FIELDS, [sea_row])
    return workbook


WORKBOOK_BUILDERS: dict[str, Any] = {
    "01-basic.xlsx": build_basic,
    "02-dates-and-prices.xlsx": build_dates_and_prices,
    "03-warnings.xlsx": build_warnings,
    "04-points-nan.xlsx": build_points_nan,
    "05-price-comma.xlsx": build_price_comma,
    "06-missing-column.xlsx": build_missing_column,
    "07-empty-columns.xlsx": build_empty_columns,
    "08-dropp-conversion.xlsx": build_dropp_conversion,
    "09-empty-rail.xlsx": build_empty_rail,
}

SHEET_ORDER = ["SEA", "RAIL", "TRUCK", "DROPP", "POINTS", "SERVICES", "SYNONYMS", "CONTAINERS"]


def write_workbook(path: Path, sheets: dict[str, SheetSpec]) -> None:
    workbook = Workbook()
    workbook.remove(workbook.active)
    for sheet_name in SHEET_ORDER:
        headers, rows = sheets[sheet_name]
        worksheet = workbook.create_sheet(sheet_name)
        worksheet.append(headers)
        for row in rows:
            worksheet.append(row)
    workbook.save(path)


def main() -> None:
    for file_name, builder in WORKBOOK_BUILDERS.items():
        path = DATA_DIR / file_name
        write_workbook(path, builder())
        print(f"wrote {path.name}")  # noqa: T201


if __name__ == "__main__":
    main()
