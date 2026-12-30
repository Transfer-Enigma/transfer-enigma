from typing import Any, Literal

from pydantic import BaseModel

UPLOADER_FIELDS_CONFIG_SETTING_GROUP = "data-import"
UPLOADER_FIELDS_CONFIG_SETTING_NAME = "uploader-fields-config"

DEFAULT_UPLOADER_FIELDS_CONFIG: dict[str, str] = {
    "column_name": "Столбец",
    "service_name": "Название",
    "description": "Короткое описание",
    "including": "Включение",
    "start_point": "Пункт отправления",
    "end_point": "Пункт прибытия",
    "dropp_off_point": "Точка сдачи дроппа",
    "company": "Линия",
    "sea_20dc": "20DC",
    "sea_20dc_currency": "1с",
    "sea_40hc": "40HC",
    "sea_40hc_currency": "2с",
    "conversation_percents": "Конвертация в Руб,%",
    "rail_20dc24t": "20dv<24т цена",
    "rail_20dc24t_currency": "1с",
    "rail_20dc28t": "20dv<28т цена",
    "rail_20dc28t_currency": "2с",
    "rail_40hc": "40hc цена",
    "rail_40hc_currency": "3с",
    "truck_20dc": "20DC",
    "truck_20dc_currency": "1с",
    "truck_40hc": "40HC",
    "truck_40hc_currency": "2с",
    "container_condition": "Условия по Контейнеру ",
    "container_transfer_terms": "Условия перевозки",
    "container_shipment_terms": "Условия поставки",
    "effective_from": "Валидность (Начало)",
    "effective_to": "Валидность (Конец)",
    "comment": "Комментарии",
    "condition": "Условия поставки",
    "terminal": "Терминал",
    "drop20": "DROPP OFF 20, USD",
    "drop40": "DROPP OFF 40, USD",
    "is_through": "Сквозной маршрут (1 - да, 0 - нет)",
    "timetable": "Расписание",
    "guard20_24": "Охрана # 20dv<24т цена",
    "guard20_24_currency": "4с",
    "guard20_28": "Охрана # 20dv<28т цена",
    "guard20_28_currency": "5с",
    "guard40": "Охрана # 40hc цена",
    "guard40_currency": "6с",
    "exp": "Экспедирование Линии",
    "exp_currency": "10c",
    "de_creditation": "Раскредитация",
    "de_creditation_currency": "12c",
    "dthc": "DTHC",
    "dthc_currency": "3с",
    "docs": "DOC",
    "docs_currency": "dc",
    "release": "Релиз",
    "release_currency": "rc",
    "tao": "ТЭО",
    "tao_currency": "tc",
    "prr": "ПРР",
    "prr_currency": "pc",
}


class ContainerPriceColumn(BaseModel):
    leg: Literal["sea", "rail", "truck"]
    price_field: str
    currency_field: str
    container: tuple[int, str, int, int]
    default_currency: str


DEFAULT_CONTAINER_PRICE_COLUMNS: list[ContainerPriceColumn] = [
    ContainerPriceColumn(
        leg="sea", price_field="sea_20dc", currency_field="sea_20dc_currency",
        container=(20, "DC", 0, 24), default_currency="USD",
    ),
    ContainerPriceColumn(
        leg="sea", price_field="sea_40dc", currency_field="sea_40dc_currency",
        container=(40, "DC", 0, 28), default_currency="USD",
    ),
    ContainerPriceColumn(
        leg="sea", price_field="sea_40hc", currency_field="sea_40hc_currency",
        container=(40, "HC", 0, 28), default_currency="USD",
    ),
    ContainerPriceColumn(
        leg="rail", price_field="rail_20dc24t", currency_field="rail_20dc24t_currency",
        container=(20, "DC", 0, 24), default_currency="РУБ",
    ),
    ContainerPriceColumn(
        leg="rail", price_field="rail_20dc28t", currency_field="rail_20dc28t_currency",
        container=(20, "DC", 24, 28), default_currency="РУБ",
    ),
    ContainerPriceColumn(
        leg="rail", price_field="rail_40dc", currency_field="rail_40dc_currency",
        container=(40, "DC", 0, 28), default_currency="РУБ",
    ),
    ContainerPriceColumn(
        leg="rail", price_field="rail_40hc", currency_field="rail_40hc_currency",
        container=(40, "HC", 0, 28), default_currency="РУБ",
    ),
    ContainerPriceColumn(
        leg="truck", price_field="truck_20dc", currency_field="truck_20dc_currency",
        container=(20, "DC", 0, 24), default_currency="РУБ",
    ),
    ContainerPriceColumn(
        leg="truck", price_field="truck_40dc", currency_field="truck_40dc_currency",
        container=(40, "DC", 0, 28), default_currency="РУБ",
    ),
    ContainerPriceColumn(
        leg="truck", price_field="truck_40hc", currency_field="truck_40hc_currency",
        container=(40, "HC", 0, 28), default_currency="РУБ",
    ),
]


def _coerce_container_price_column(entry: Any) -> ContainerPriceColumn:
    if isinstance(entry, ContainerPriceColumn):
        return entry
    if isinstance(entry, dict):
        return ContainerPriceColumn(**entry)
    return entry


def container_price_columns_for(fields_config: Any) -> list[ContainerPriceColumn]:
    entries = getattr(fields_config, "container_price_columns", None)
    if not entries:
        return list(DEFAULT_CONTAINER_PRICE_COLUMNS)
    return [_coerce_container_price_column(entry) for entry in entries]


def container_price_columns_for_leg(fields_config: Any, leg: str) -> list[ContainerPriceColumn]:
    return [
        entry for entry in container_price_columns_for(fields_config) if entry.leg == leg
    ]


class UploaderFieldsConfig(BaseModel):
    # SERVICES
    column_name: str
    service_name: str
    description: str
    including: str

    # ROUTES
    route_type: str = "_route_type"

    start_point: str
    end_point: str
    dropp_off_point: str
    terminal: str

    effective_from: str
    effective_to: str

    container_transfer_terms: str
    container_shipment_terms: str
    container_condition: str

    company: str
    comment: str
    timetable: str
    is_through: str

    conversation_percents: str
    sea_20dc: str
    sea_20dc_currency: str
    sea_40hc: str
    sea_40hc_currency: str
    rail_20dc24t: str
    rail_20dc24t_currency: str
    rail_20dc28t: str
    rail_20dc28t_currency: str
    rail_40hc: str
    rail_40hc_currency: str
    truck_20dc: str
    truck_20dc_currency: str
    truck_40hc: str
    truck_40hc_currency: str
    sea_40dc: str = ""
    sea_40dc_currency: str = ""
    rail_40dc: str = ""
    rail_40dc_currency: str = ""
    truck_40dc: str = ""
    truck_40dc_currency: str = ""
    drop20: str
    drop40: str

    # SERVICE PRICES
    # rail
    guard20_24: str
    guard20_24_currency: str
    guard20_28: str
    guard20_28_currency: str
    guard40: str
    guard40_currency: str
    exp: str
    exp_currency: str
    de_creditation: str
    de_creditation_currency: str
    # sea
    dthc: str
    dthc_currency: str
    # all
    docs: str
    docs_currency: str
    release: str
    release_currency: str
    tao: str
    tao_currency: str
    prr: str
    prr_currency: str

    exp_vat: str = ""
    de_creditation_vat: str = ""
    dthc_vat: str = ""
    docs_vat: str = ""
    release_vat: str = ""
    tao_vat: str = ""
    prr_vat: str = ""
    guard20_24_vat: str = ""
    guard20_28_vat: str = ""
    guard40_vat: str = ""

    services: set[str] = {
        "exp",
        "de_creditation",
        "dthc",
        "docs",
        "release",
        "tao",
        "prr",
    }
    services_with_container: dict[str, tuple[int, str, int, int]] = {
        "guard20_24": (20, "DC", 0, 24),
        "guard20_28": (20, "DC", 24, 28),
        "guard40": (40, "HC", 0, 28),
    }
    container_price_columns: list[ContainerPriceColumn] = list(DEFAULT_CONTAINER_PRICE_COLUMNS)
