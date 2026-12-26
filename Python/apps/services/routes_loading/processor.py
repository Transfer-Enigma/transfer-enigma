import re
from collections import defaultdict
from typing import Any, cast

import pandas as pd
from pandas import DataFrame
from services.point_synonyms.apply import (
    _detect_value_lang,
    apply_point_synonyms,
    load_synonym_rules,
    point_columns,
)
from services.routes_loading.detail.helpers import (
    format_date,
    is_invalid_currency,
    none_filter,
    parse_is_through,
    parse_price,
    price_filter,
)
from services.routes_loading.detail.uploader import (
    ContainerRawType,
    create_dropp,
    create_route,
    load_companies,
    load_containers,
    load_dropp,
    load_points,
    load_routes,
    load_services,
    load_synonyms,
)
from shared.exceptions.routes_loading import (
    InvalidRouteTypeException,
    LoadingErrorException,
    PointsWithNanException,
)
from shared.models.lang import Lang
from shared.models.upoader_fields_config import UploaderFieldsConfig
from shared.orm.point_synonym import PointSynonymApplyMode
from shared.orm.route import (
    ContainerOwner,
    ContainerShipmentTerms,
    ContainerTransferTerms,
    RouteType,
)


def remove_extra_spaces(value):
    if isinstance(value, str):
        return re.sub(r" {2,}", " ", value.strip())
    return value


def select_cols(processed_df: DataFrame, cols: list[str]):
    return processed_df[processed_df.columns.intersection(cols)]


def _as_none_object(series):
    return series.map(lambda value: None if pd.isna(value) else value).astype(object)


def _routes_of_type(routes_df: DataFrame, route_type: RouteType):
    if route_type in routes_df.index.get_level_values(0):
        return routes_df.loc[[route_type]]
    return routes_df.iloc[0:0]


def process_numeric_and_string_cols(processed_df: DataFrame, numeric_cols: set[str]):
    string_cols = {col for col in processed_df.columns if col not in numeric_cols}
    numeric_cols = {col for col in numeric_cols if col in processed_df.columns}

    if string_cols:
        string_cols_list = list(string_cols)
        processed_df[string_cols_list] = (
            processed_df[string_cols_list]
            .apply(lambda x: x.str.strip() if x.dtype == "str" else x)
            .apply(remove_extra_spaces)
        )

    if numeric_cols:
        numeric_cols_list = list(numeric_cols)
        processed_df[numeric_cols_list] = processed_df[numeric_cols_list].map(
            lambda x: (
                x.replace("%", "").replace("$", "").replace(" ", "")
                if isinstance(x, str) else x
            )
        )

    return processed_df


def process_points_services_effectivity(
    processed_df: DataFrame,
    warnings,
    fields_config:
    UploaderFieldsConfig,
    ws_name: str,
):
    for column in (fields_config.company, fields_config.start_point, fields_config.end_point):
        processed_df[column] = _as_none_object(processed_df[column])

    processed_df[fields_config.company] = (
        processed_df[fields_config.company].apply(none_filter).str.strip().str.upper()
    )

    processed_df[fields_config.start_point] = processed_df[fields_config.start_point].apply(none_filter).str.strip()
    processed_df[fields_config.end_point] = processed_df[fields_config.end_point].apply(none_filter).str.strip()
    if fields_config.terminal in processed_df.columns:
        processed_df[fields_config.terminal] = _as_none_object(processed_df[fields_config.terminal])
        processed_df[fields_config.terminal] = processed_df[fields_config.terminal].str.strip().str.upper()

    if fields_config.dropp_off_point in processed_df.columns:
        processed_df[fields_config.dropp_off_point] = _as_none_object(processed_df[fields_config.dropp_off_point])
        processed_df[fields_config.dropp_off_point] = (
            processed_df[fields_config.dropp_off_point].apply(none_filter).str.strip()
        )

    processed_df[fields_config.effective_from] = (
        processed_df[fields_config.effective_from].apply(none_filter).apply(format_date)
    )
    processed_df[fields_config.effective_to] = (
        processed_df[fields_config.effective_to].apply(none_filter).apply(format_date)
    )

    # remove rows without dates
    df_dropna_subset = [
        fields_config.effective_from,
        fields_config.effective_to,
    ]

    missing_idx = []
    for col in df_dropna_subset:
        missing_idx += processed_df[processed_df[col].isna()].index.tolist()

    if missing_idx:
        warnings.append(("UnsupportedDateFormat", tuple(row_idx for row_idx in missing_idx), ws_name))

    return processed_df.dropna(ignore_index=False, subset=df_dropna_subset)


def _collect_invalid_cells(df: DataFrame, columns, warnings, ws_name: str, is_invalid):
    invalid_cells = []
    for column in columns:
        if column not in df.columns:
            continue
        for row_index, value in df[column].items():
            if is_invalid(value):
                invalid_cells.append((row_index, column))
    if invalid_cells:
        warnings.append(("InvalidCellValues", tuple(invalid_cells), ws_name))


def _collect_inverted_periods(df: DataFrame, fields_config: UploaderFieldsConfig, warnings, ws_name: str):
    inverted = tuple(
        row_index
        for row_index, start, end in zip(
            df.index,
            df[fields_config.effective_from],
            df[fields_config.effective_to],
        )
        if pd.notna(start) and pd.notna(end) and str(start) > str(end)
    )
    if inverted:
        warnings.append(("InvalidEffectivePeriod", inverted, ws_name))


def _normalize_is_through(df: DataFrame, fields_config: UploaderFieldsConfig, warnings, ws_name: str):
    column = fields_config.is_through
    if column not in df.columns:
        return
    normalized = []
    invalid_cells = []
    for row_index, value in df[column].items():
        parsed, is_invalid = parse_is_through(value)
        normalized.append(parsed)
        if is_invalid:
            invalid_cells.append((row_index, column))
    df[column] = pd.Series(normalized, index=df.index)
    if invalid_cells:
        warnings.append(("InvalidCellValues", tuple(invalid_cells), ws_name))


def _invalid_conversion_cells(series, column) -> list[tuple[int, str]]:
    invalid_cells = []
    for row_index, value in series.items():
        if isinstance(value, str):
            cleaned = remove_extra_spaces(value.strip()).rstrip("%").rstrip()
            if cleaned:
                try:
                    float(cleaned)
                except ValueError:
                    invalid_cells.append((row_index, column))
    return invalid_cells


def _convert_conversation_value(x):
    if isinstance(x, str):
        try:
            return float(remove_extra_spaces(x.strip()).rstrip("%").rstrip())
        except ValueError:
            return 0
    return x * 100 if isinstance(x, float) else x


def process_conversion_percents(
    processed_df: DataFrame,
    fields_config: UploaderFieldsConfig,
    warnings=None,
    ws_name=None,
):
    column = fields_config.conversation_percents
    if column not in processed_df.columns:
        return processed_df

    if warnings is not None:
        invalid_cells = _invalid_conversion_cells(processed_df[column], column)
        if invalid_cells:
            warnings.append(("InvalidCellValues", tuple(invalid_cells), ws_name))

    processed_df[column] = processed_df[column].apply(_convert_conversation_value).fillna(0)
    return processed_df


def _ensure_required_columns(df: DataFrame, fields_config: UploaderFieldsConfig):
    for column in (
        fields_config.start_point,
        fields_config.end_point,
        fields_config.company,
        fields_config.effective_from,
        fields_config.effective_to,
    ):
        _ensure_column(df, column)


def process_dropp_df(processed_dropp_df: DataFrame, warnings, fields_config: UploaderFieldsConfig):
    processed_dropp_df = select_cols(
        processed_dropp_df,
        fields_config.model_dump(exclude={"services", "services_with_container"}).values(),
    )
    _ensure_required_columns(processed_dropp_df, fields_config)
    processed_dropp_df = process_numeric_and_string_cols(
        processed_dropp_df,
        {
            fields_config.drop20,
            fields_config.drop40,
            fields_config.conversation_percents,
        },
    )

    _collect_invalid_cells(
        processed_dropp_df,
        [fields_config.drop20, fields_config.drop40],
        warnings,
        "DROPP",
        lambda value: parse_price(value)[1],
    )
    processed_dropp_df[fields_config.drop20] = processed_dropp_df[fields_config.drop20].apply(price_filter)
    processed_dropp_df[fields_config.drop40] = processed_dropp_df[fields_config.drop40].apply(price_filter)

    processed_dropp_df = process_points_services_effectivity(processed_dropp_df, warnings, fields_config, "DROPP")
    processed_dropp_df = process_conversion_percents(processed_dropp_df, fields_config, warnings, "DROPP")
    processed_dropp_df[fields_config.container_condition] = (
        processed_dropp_df[fields_config.container_condition].apply(none_filter)
    )

    missing_info_about_id = defaultdict(list)
    df_dropna_subset = [
        fields_config.start_point,
        fields_config.end_point,
        fields_config.effective_from,
        fields_config.effective_to,
        fields_config.company,
    ]

    for col in df_dropna_subset:
        missing_idx = processed_dropp_df[processed_dropp_df[col].isna()].index.tolist()
        for _id in missing_idx:
            missing_info_about_id[_id].append(col)

    missing_info = tuple(
        {"row_index": row_id, "skipped_columns": columns}
        for row_id, columns in missing_info_about_id.items()
    )

    if missing_info:
        warnings.append(("MissingRoutesDataException", missing_info, "DROPP"))

    processed_dropp_df = processed_dropp_df.dropna(subset=df_dropna_subset)
    _collect_inverted_periods(processed_dropp_df, fields_config, warnings, "DROPP")

    processed_dropp_df = processed_dropp_df.astype({
        fields_config.container_condition: "str",
    })
    processed_dropp_df.loc[
        processed_dropp_df[fields_config.container_condition].isna(), fields_config.container_condition
    ] = ContainerOwner.COC.value

    return processed_dropp_df


def process_routes_df(processed_routes_df, route_type: RouteType, warnings, fields_config: UploaderFieldsConfig):
    processed_routes_df = select_cols(
        processed_routes_df,
        fields_config.model_dump(exclude={"services", "services_with_container"}).values(),
    )
    _ensure_required_columns(processed_routes_df, fields_config)

    processed_routes_df = process_numeric_and_string_cols(
        processed_routes_df,
        {
            fields_config.sea_20dc,
            fields_config.sea_40dc,
            fields_config.sea_40hc,
            fields_config.rail_40dc,
            fields_config.rail_40hc,
            fields_config.rail_20dc24t,
            fields_config.rail_20dc28t,
            fields_config.truck_20dc,
            fields_config.truck_40dc,
            fields_config.truck_40hc,
            fields_config.conversation_percents,
            *(getattr(fields_config, service_column) for service_column in fields_config.services),
            *(getattr(fields_config, service_column) for service_column in fields_config.services_with_container),
        },
    )

    processed_routes_df = process_points_services_effectivity(
        processed_routes_df,
        warnings,
        fields_config,
        route_type.value,
    )
    processed_routes_df = process_conversion_percents(processed_routes_df, fields_config, warnings, route_type.value)

    routes_df_dropna_subset = [
        col for col in [
            fields_config.start_point,
            fields_config.end_point,
            fields_config.effective_from,
            fields_config.effective_to,
            fields_config.company,
        ] if col in processed_routes_df.columns
    ]
    missing_info_about_id = defaultdict(list)

    for col in routes_df_dropna_subset:
        missing_idx = processed_routes_df[processed_routes_df[col].isna()].index.tolist()
        for _id in missing_idx:
            missing_info_about_id[_id].append(col)

    missing_info = tuple(
        {"row_index": row_id, "skipped_columns": columns}
        for row_id, columns in missing_info_about_id.items()
    )

    if missing_info:
        warnings.append(("MissingRoutesDataException", missing_info, route_type.value))

    processed_routes_df = processed_routes_df.dropna(subset=routes_df_dropna_subset)

    route_price_columns = {
        RouteType.SEA: [fields_config.sea_20dc, fields_config.sea_40dc, fields_config.sea_40hc],
        RouteType.RAIL: [
            fields_config.rail_20dc24t,
            fields_config.rail_20dc28t,
            fields_config.rail_40dc,
            fields_config.rail_40hc,
        ],
        RouteType.TRUCK: [fields_config.truck_20dc, fields_config.truck_40dc, fields_config.truck_40hc],
    }[route_type]
    service_price_columns = [
        *(getattr(fields_config, name) for name in fields_config.services),
        *(getattr(fields_config, name) for name in fields_config.services_with_container),
    ]
    _collect_invalid_cells(
        processed_routes_df,
        [*route_price_columns, *service_price_columns],
        warnings,
        route_type.value,
        lambda value: parse_price(value)[1],
    )
    route_currency_columns = {
        RouteType.SEA: [
            fields_config.sea_20dc_currency,
            fields_config.sea_40dc_currency,
            fields_config.sea_40hc_currency,
        ],
        RouteType.RAIL: [
            fields_config.rail_20dc24t_currency,
            fields_config.rail_20dc28t_currency,
            fields_config.rail_40dc_currency,
            fields_config.rail_40hc_currency,
        ],
        RouteType.TRUCK: [
            fields_config.truck_20dc_currency,
            fields_config.truck_40dc_currency,
            fields_config.truck_40hc_currency,
        ],
    }[route_type]
    service_currency_columns = [
        getattr(fields_config, f"{name}_currency")
        for name in (*fields_config.services, *fields_config.services_with_container)
    ]
    _collect_invalid_cells(
        processed_routes_df,
        [*route_currency_columns, *service_currency_columns],
        warnings,
        route_type.value,
        is_invalid_currency,
    )
    _collect_inverted_periods(processed_routes_df, fields_config, warnings, route_type.value)

    if route_type is RouteType.SEA:
        processed_routes_df[fields_config.sea_20dc] = (
            processed_routes_df[fields_config.sea_20dc].apply(price_filter)
        )
        if fields_config.sea_40dc in processed_routes_df.columns:
            processed_routes_df[fields_config.sea_40dc] = (
                processed_routes_df[fields_config.sea_40dc].apply(price_filter)
            )
        processed_routes_df[fields_config.sea_40hc] = (
            processed_routes_df[fields_config.sea_40hc].apply(price_filter)
        )
    elif route_type is RouteType.RAIL:
        if fields_config.rail_40dc in processed_routes_df.columns:
            processed_routes_df[fields_config.rail_40dc] = (
                processed_routes_df[fields_config.rail_40dc].apply(price_filter)
            )
        processed_routes_df[fields_config.rail_40hc] = (
            processed_routes_df[fields_config.rail_40hc].apply(price_filter)
        )
        processed_routes_df[fields_config.rail_20dc24t] = (
            processed_routes_df[fields_config.rail_20dc24t].apply(price_filter)
        )
        processed_routes_df[fields_config.rail_20dc28t] = (
            processed_routes_df[fields_config.rail_20dc28t].apply(price_filter)
        )
    elif route_type is RouteType.TRUCK:
        processed_routes_df[fields_config.truck_20dc] = (
            processed_routes_df[fields_config.truck_20dc].apply(price_filter)
        )
        if fields_config.truck_40dc in processed_routes_df.columns:
            processed_routes_df[fields_config.truck_40dc] = (
                processed_routes_df[fields_config.truck_40dc].apply(price_filter)
            )
        processed_routes_df[fields_config.truck_40hc] = (
            processed_routes_df[fields_config.truck_40hc].apply(price_filter)
        )
    else:
        raise InvalidRouteTypeException(route_type)

    _apply_route_defaults(processed_routes_df, route_type, fields_config)
    _normalize_is_through(processed_routes_df, fields_config, warnings, route_type.value)
    _normalize_string_columns(processed_routes_df, fields_config)

    processed_routes_df[fields_config.route_type] = route_type

    return processed_routes_df


def _ensure_column(df: DataFrame, col_name: str, default_value=None, fillna_value=None):
    if col_name not in df.columns:
        df[col_name] = default_value
    elif fillna_value is not None:
        df[col_name] = df[col_name].fillna(fillna_value)


def _apply_route_defaults(df: DataFrame, route_type: RouteType, fc: UploaderFieldsConfig):
    container_defaults = [
        (fc.container_condition, ContainerOwner.COC.value),
        (fc.container_transfer_terms, ContainerTransferTerms.FILO.value),
        (fc.container_shipment_terms, ContainerShipmentTerms.FOR.value),
    ]

    for col_name, default in container_defaults:
        if col_name in df.columns:
            df[col_name] = df[col_name].fillna(default).astype(str)
        else:
            df[col_name] = default

    _ensure_column(df, fc.is_through, True, True)
    _ensure_column(df, fc.conversation_percents, 0, 0)

    for col_name in [fc.dropp_off_point, fc.comment, fc.timetable]:
        _ensure_column(df, col_name)

    # SEA leg currencies default to USD like the uploader; other legs keep the rouble default.
    match route_type:
        case RouteType.TRUCK:
            price_cols = [fc.truck_20dc_currency, fc.truck_40dc_currency, fc.truck_40hc_currency]
            default_currency = "РУБ"
        case RouteType.SEA:
            price_cols = [fc.sea_20dc_currency, fc.sea_40dc_currency, fc.sea_40hc_currency]
            default_currency = "USD"
        case RouteType.RAIL:
            price_cols = [
                fc.rail_20dc24t_currency, fc.rail_20dc28t_currency,
                fc.rail_40dc_currency, fc.rail_40hc_currency,
            ]
            default_currency = "РУБ"
        case _:
            price_cols = []
            default_currency = "РУБ"

    for price_col in price_cols:
        if price_col:
            _ensure_column(df, price_col, default_currency, default_currency)


def _normalize_string_columns(df: DataFrame, fc: UploaderFieldsConfig):
    df[fc.company] = (
        df[fc.company]
        .astype("string")
        .str.strip()
        .str.upper()
    )
    df[fc.start_point] = df[fc.start_point].astype("string").str.strip()
    df[fc.end_point] = df[fc.end_point].astype("string").str.strip()


def merge_points_with_terminal(
    points_df: DataFrame,
    data_df: DataFrame,
    fields_config: UploaderFieldsConfig,
    concat_field: str,
):
    return pd.concat((
        pd.merge(
            points_df.copy(),
            data_df[[concat_field, fields_config.terminal]],
            left_on="city",
            right_on=concat_field,
        ),
        pd.merge(
            points_df.copy(),
            data_df[[concat_field, fields_config.terminal]],
            left_on="RU_city",
            right_on=concat_field,
        ),
    ))


def points_city_concat_terminal(points_df_merged_with_terminal: DataFrame, fields_config: UploaderFieldsConfig):
    points_df_merged_with_terminal = points_df_merged_with_terminal[list(
        set(points_df_merged_with_terminal.columns)
        - {fields_config.start_point, fields_config.end_point}
    )].drop_duplicates()

    points_df_merged_with_terminal["city"] = (
        points_df_merged_with_terminal["city"]
        + " ("
        + points_df_merged_with_terminal[fields_config.terminal]
        + ")"
    )
    points_df_merged_with_terminal["RU_city"] = (
        points_df_merged_with_terminal["RU_city"]
        + " ("
        + points_df_merged_with_terminal[fields_config.terminal]
        + ")"
    )

    return points_df_merged_with_terminal[list(
        set(points_df_merged_with_terminal.columns)
        - {fields_config.terminal}
    )]


SheetSynonymRule = tuple[int, Lang, str, list[str], PointSynonymApplyMode]


def _clean_synonym_cell(value: object) -> str:
    if isinstance(value, str):
        return value.strip()
    if value is None or pd.isna(value):
        return ""
    return str(value).strip()


def _synonym_name_valid(name: str, lang: Lang) -> bool:
    """A plain, non-empty name whose detected script matches the declared language."""
    return (
        bool(name)
        and "(" not in name
        and ")" not in name
        and _detect_value_lang(name) == lang
    )


def _clean_synonym_variants(cells: list[str], lang: Lang, origin: str) -> list[str] | None:
    """Clean variant cells; None when any variant fails validation.

    Empty cells are skipped; origin-equal and duplicate variants are dropped.
    """
    variants: list[str] = []
    seen: set[str] = set()
    for cell in cells:
        if not cell:
            continue
        if not _synonym_name_valid(cell, lang):
            return None
        if cell.casefold() == origin.casefold() or cell in seen:
            continue
        seen.add(cell)
        variants.append(cell)
    return variants


def _parse_synonym_row(cells: list[str]) -> tuple[Lang, str, list[str], PointSynonymApplyMode] | None:
    origin = cells[0]
    lang_raw = cells[1] if len(cells) > 1 else ""
    try:
        lang = Lang(lang_raw.upper())
        mode = PointSynonymApplyMode(cells[2].upper() if len(cells) > 2 else "")
    except ValueError:
        return None
    if not _synonym_name_valid(origin, lang):
        return None
    variants = _clean_synonym_variants(cells[3:], lang, origin)
    if variants is None:
        return None
    return lang, origin, variants, mode


def parse_synonyms_sheet(
    synonyms_df: DataFrame,
) -> tuple[dict[PointSynonymApplyMode, list[SheetSynonymRule]], list[int]]:
    """Parse one synonyms sheet: origin | lang (RU/EN) | type (apply mode) | variants, one per cell.

    Every cell is stripped; blank rows are skipped. A row is invalid when the
    origin is empty or bracketed, the language code is not RU/EN, the type is
    not an apply mode, or a name's detected script does not match the declared
    language. Duplicate (type, lang, origin) rows merge their variants.
    Returns rules grouped by type in first-occurrence order plus 0-based
    invalid row indices.
    """
    merged: dict[tuple[PointSynonymApplyMode, Lang, str], SheetSynonymRule] = {}
    invalid: list[int] = []
    for row_index, row in enumerate(synonyms_df.itertuples(index=False, name=None)):
        cells = [_clean_synonym_cell(value) for value in row]
        if not any(cells):
            continue
        parsed = _parse_synonym_row(cells)
        if parsed is None:
            invalid.append(row_index)
            continue
        lang, origin, variants, mode = parsed
        key = (mode, lang, origin)
        if key in merged:
            existing = merged[key][3]
            for variant in variants:
                if variant not in existing:
                    existing.append(variant)
        else:
            merged[key] = (row_index, lang, origin, variants, mode)
    grouped: dict[PointSynonymApplyMode, list[SheetSynonymRule]] = {}
    for rule in merged.values():
        grouped.setdefault(rule[4], []).append(rule)
    return grouped, invalid


CONTAINER_SHEET_COLUMNS = ("size", "type", "weight_from", "weight_to", "name")


def _container_number(value: object) -> float | None:
    if value is None or isinstance(value, bool):
        return None
    if isinstance(value, str):
        cleaned = value.strip().replace(" ", "")
        if not cleaned:
            return None
        try:
            return float(cleaned)
        except ValueError:
            return None
    if pd.isna(value):
        return None
    try:
        return float(value)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return None


def _container_cell_text(value: object) -> str:
    if isinstance(value, str):
        return value.strip()
    if value is None or pd.isna(value):
        return ""
    return str(value).strip()


def _parse_container_row(cells: dict[str, object]) -> ContainerRawType | None:
    size_number = _container_number(cells.get("size"))
    if size_number is None or not size_number.is_integer() or size_number <= 0:
        return None
    container_type = _container_cell_text(cells.get("type")).upper()
    if container_type not in ("DC", "HC"):
        return None
    weight_from = _container_number(cells.get("weight_from"))
    weight_to = _container_number(cells.get("weight_to"))
    if weight_from is None or weight_to is None or weight_from > weight_to:
        return None
    name = _container_cell_text(cells.get("name"))
    if not name or len(name) > 30:
        return None
    return {
        "size": int(size_number),
        "type": container_type,
        "weight_from": weight_from,
        "weight_to": weight_to,
        "name": name,
    }


def parse_containers_sheet(containers_df: DataFrame) -> tuple[list[ContainerRawType], list[int]]:
    """Parse one containers sheet by its fixed headers: size | type | weight_from | weight_to | name.

    Blank rows are skipped. A row is invalid when the size is not a positive
    integer, the type is not DC/HC, a weight is not numeric or the range is
    inverted, or the name is empty or longer than the container name column.
    A repeated (size, type, weight_from, weight_to) uid is invalid too: the
    first row wins. Returns valid container rows plus 0-based invalid indices.
    """
    positions = {
        str(column).strip().lower(): position
        for position, column in enumerate(containers_df.columns)
    }
    containers: list[ContainerRawType] = []
    invalid: list[int] = []
    seen_uids: set[tuple[int, str, float, float]] = set()
    for row_index, row in enumerate(containers_df.itertuples(index=False, name=None)):
        if not any(_container_cell_text(value) for value in row):
            continue
        cells = {
            column: row[positions[column]] if column in positions else None
            for column in CONTAINER_SHEET_COLUMNS
        }
        parsed = _parse_container_row(cells)
        if parsed is None:
            invalid.append(row_index)
            continue
        uid = (
            int(cast(float, parsed["size"])),
            str(parsed["type"]),
            float(cast(float, parsed["weight_from"])),
            float(cast(float, parsed["weight_to"])),
        )
        if uid in seen_uids:
            invalid.append(row_index)
            continue
        seen_uids.add(uid)
        containers.append(parsed)
    return containers, invalid


async def load_data(  # noqa: C901
    db_session,
    sea_routes_df: DataFrame,
    rail_routes_df: DataFrame,
    truck_routes_df: DataFrame | None,
    dropp_df: DataFrame,
    services_df: DataFrame,
    points_df: DataFrame,
    fields_config: UploaderFieldsConfig,
    load_on_warnings: bool = False,
    synonyms_df: DataFrame | None = None,
    containers_df: DataFrame | None = None,
):
    warnings: list[Any] = []

    sheet_synonyms: dict[PointSynonymApplyMode, list[SheetSynonymRule]] = {}
    if synonyms_df is not None:
        sheet_synonyms, invalid_rows = parse_synonyms_sheet(synonyms_df)
        if invalid_rows:
            warnings.append(("InvalidSynonymRow", tuple(invalid_rows), "Синонимы"))

    sheet_containers: list[ContainerRawType] = []
    if containers_df is not None:
        sheet_containers, invalid_container_rows = parse_containers_sheet(containers_df)
        if invalid_container_rows:
            warnings.append(("InvalidContainerRow", tuple(invalid_container_rows), "Контейнеры"))
    synonym_rules = await load_synonym_rules(db_session)

    # Sheet LOAD rules also apply to this very import (DB rules win ties).
    synonym_rules = [
        *synonym_rules,
        *(
            (lang, synonym, origin)
            for _index, lang, origin, variants, _mode in sheet_synonyms.get(PointSynonymApplyMode.LOAD, [])
            for synonym in variants
        ),
    ]
    columns = point_columns(fields_config)
    for frame in (points_df, sea_routes_df, rail_routes_df, truck_routes_df, dropp_df):
        if frame is not None:
            apply_point_synonyms(frame, synonym_rules, columns)

    # cleanup DF points
    points_df = points_df.apply(lambda x: x.str.strip() if x.dtype == "str" else x)
    points_df = points_df.drop_duplicates(subset=["city", "country"], ignore_index=False)

    points_rows_with_nan = [i + 2 for i in points_df[points_df.isna().any(axis=1)].index.tolist()]
    if points_rows_with_nan:
        raise PointsWithNanException(points_rows_with_nan)

    # cleanup DF services
    services_df = services_df.apply(lambda x: x.str.strip() if x.dtype == "str" else x)

    services_fingerprint = [
        fields_config.column_name,
        fields_config.service_name,
    ]
    services_df = services_df.dropna(ignore_index=False, subset=services_fingerprint)
    services_df = services_df.drop_duplicates(subset=services_fingerprint, ignore_index=False)

    # process routes and setup new index for correct concatenation
    sea_routes_df = process_routes_df(sea_routes_df, RouteType.SEA, warnings, fields_config)
    sea_routes_df["Index"] = sea_routes_df.index.to_series()
    sea_routes_df = sea_routes_df.set_index([fields_config.route_type, "Index"])

    rail_routes_df = process_routes_df(rail_routes_df, RouteType.RAIL, warnings, fields_config)
    rail_routes_df["Index"] = rail_routes_df.index.to_series()
    rail_routes_df = rail_routes_df.set_index([fields_config.route_type, "Index"])

    all_route_dfs = [sea_routes_df, rail_routes_df]
    del sea_routes_df, rail_routes_df

    if truck_routes_df is not None and not truck_routes_df.empty:
        truck_routes_df = process_routes_df(truck_routes_df, RouteType.TRUCK, warnings, fields_config)
        truck_routes_df["Index"] = truck_routes_df.index.to_series()
        truck_routes_df = truck_routes_df.set_index([fields_config.route_type, "Index"])
        all_route_dfs.append(truck_routes_df)
    del truck_routes_df

    routes_df: DataFrame = pd.concat(all_route_dfs, ignore_index=False)

    # cleanup dropp
    dropp_df = process_dropp_df(dropp_df, warnings, fields_config)

    # Merging points with terminals
    has_terminal = fields_config.terminal in routes_df.columns
    routes_with_terminal = (
        routes_df.dropna(subset=[fields_config.terminal])[
            [fields_config.start_point, fields_config.end_point, fields_config.terminal]
        ] if has_terminal
        else pd.DataFrame(columns=[fields_config.start_point, fields_config.end_point, fields_config.terminal])
    )
    dropp_with_terminal = dropp_df.dropna(subset=[fields_config.terminal])[[
        fields_config.start_point,
        fields_config.end_point,
        fields_config.terminal,
    ]]

    points_df_merged_with_terminal = pd.concat((
        merge_points_with_terminal(
            points_df,
            _routes_of_type(routes_with_terminal, RouteType.SEA),
            fields_config,
            fields_config.end_point,
        ),
        merge_points_with_terminal(
            points_df,
            _routes_of_type(routes_with_terminal, RouteType.RAIL),
            fields_config,
            fields_config.start_point,
        ),
        merge_points_with_terminal(
            points_df,
            dropp_with_terminal,
            fields_config,
            fields_config.start_point,
        ),
    ))

    points_df = pd.concat((
        points_df,
        points_city_concat_terminal(points_df_merged_with_terminal, fields_config),
    )).drop_duplicates()
    del points_df_merged_with_terminal

    # add terminal to the start/end point in routes
    if has_terminal:
        mask = routes_df[fields_config.terminal].notna()
        mask &= routes_df[fields_config.terminal].str.strip() != ""

        sea_mask = (routes_df.index.get_level_values(fields_config.route_type) == RouteType.SEA) & mask
        routes_df.loc[sea_mask, fields_config.end_point] = (
            routes_df.loc[sea_mask, fields_config.end_point]
            + " (" + routes_df.loc[sea_mask, fields_config.terminal] + ")"
        )

        rail_mask = (routes_df.index.get_level_values(fields_config.route_type) == RouteType.RAIL) & mask
        routes_df.loc[rail_mask, fields_config.start_point] = (
            routes_df.loc[rail_mask, fields_config.start_point]
            + " (" + routes_df.loc[rail_mask, fields_config.terminal] + ")"
        )

    # do the same for dropp off
    mask = dropp_df[fields_config.terminal].notna()
    mask &= dropp_df[fields_config.terminal].str.strip() != ""

    dropp_df.loc[mask, fields_config.start_point] = (
        dropp_df.loc[mask, fields_config.start_point] + " (" + dropp_df.loc[mask, fields_config.terminal] + ")"
    )

    # load points
    points_data = await load_points(db_session, points_df) or []
    del points_df

    # hash points
    hashed_points = {}
    for point in points_data:
        hashed_points[point.city.lower()] = hashed_points[point.RU_city.lower()] = point
    points = hashed_points

    # load companies
    companies = await load_companies(
        db_session,
        set(routes_df[fields_config.company].tolist()) | set(dropp_df[fields_config.company].tolist()),
    )

    # load containers: sheet rows come later, so their name wins on upsert
    containers = await load_containers(db_session, [
        {"size": 20, "weight_from": 0, "weight_to": 24, "type": "DC", "name": "20DC≤24t"},
        {"size": 20, "weight_from": 24, "weight_to": 28, "type": "DC", "name": "20DC 24-28t"},
        {"size": 40, "weight_from": 0, "weight_to": 28, "type": "DC", "name": "40DC≤28t"},
        {"size": 40, "weight_from": 0, "weight_to": 28, "type": "HC", "name": "40HC≤28t"},
        *sheet_containers,
    ])

    # load services
    services = await load_services(db_session, services_df, fields_config)
    del services_df

    if fields_config.dropp_off_point in routes_df.columns:
        unknown_dropp = []
        for (route_type_value, row_index), row in routes_df.iterrows():
            dropp_value = row[fields_config.dropp_off_point]
            if pd.notna(dropp_value) and str(dropp_value).strip().lower() not in points:
                unknown_dropp.append((route_type_value.value, row_index, str(dropp_value)))
        if unknown_dropp:
            warnings.append(("UnknownDroppOffPoint", tuple(unknown_dropp), ""))

    # load routes
    routes_lst = []

    for index, row in routes_df.iterrows():
        route_type, i = index
        try:
            route = create_route(containers, companies, points, services, row, fields_config, route_type)
        except (LoadingErrorException, ValueError) as e:
            warnings.append((e, i, route_type))
            continue

        if route:
            routes_lst.append(route)

    del routes_df

    # load dropp
    dropp_lst = []

    for i, row in dropp_df.iterrows():
        try:
            drop = create_dropp(containers, companies, points, row, fields_config)
        except (LoadingErrorException, ValueError) as e:
            warnings.append((e, i, None))
            continue

        if drop:
            dropp_lst.append(drop)

    del dropp_df

    if warnings and not load_on_warnings:
        return False, {"inserted": 0, "updated": 0}, warnings

    inserted, updated = await load_routes(db_session, routes_lst)
    await load_dropp(db_session, dropp_lst)
    await load_synonyms(db_session, sheet_synonyms)
    return True, {"inserted": inserted, "updated": updated}, warnings
