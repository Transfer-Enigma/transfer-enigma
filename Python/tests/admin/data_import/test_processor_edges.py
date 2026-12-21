import pandas as pd
import pytest
from services.routes_loading.detail.uploader import create_route
from services.routes_loading.processor import (
    _routes_of_type,
    process_conversion_percents,
    process_points_services_effectivity,
    process_routes_df,
)
from shared.exceptions.routes_loading import InvalidRouteConditionException
from shared.models.upoader_fields_config import DEFAULT_UPLOADER_FIELDS_CONFIG, UploaderFieldsConfig
from shared.orm.route import RouteType

FC = UploaderFieldsConfig.model_validate(DEFAULT_UPLOADER_FIELDS_CONFIG)


def test_empty_terminal_and_dropp_columns_do_not_crash() -> None:
    df = pd.DataFrame({
        FC.start_point: ["Alpha"],
        FC.end_point: ["Beta"],
        FC.company: ["CO"],
        FC.terminal: [float("nan")],
        FC.dropp_off_point: [float("nan")],
        FC.effective_from: ["2030-01-01"],
        FC.effective_to: ["2030-12-31"],
    })
    warnings: list = []
    out = process_points_services_effectivity(df, warnings, FC, "SEA")
    assert len(out) == 1
    assert warnings == []


def test_conversion_percents_fills_missing_with_zero() -> None:
    df = pd.DataFrame({FC.conversation_percents: [float("nan"), "7%", 5]})
    out = process_conversion_percents(df, FC)
    assert out[FC.conversation_percents].iloc[0] == 0
    assert float(out[FC.conversation_percents].iloc[1]) == 7.0
    assert out[FC.conversation_percents].iloc[2] == 5


def test_routes_of_type_missing_slice_is_empty() -> None:
    df = pd.DataFrame({"x": [1]})
    df.index = pd.MultiIndex.from_tuples([(RouteType.SEA, 0)], names=[FC.route_type, "Index"])
    assert len(_routes_of_type(df, RouteType.SEA)) == 1
    assert len(_routes_of_type(df, RouteType.RAIL)) == 0


def test_process_routes_df_warns_on_invalid_price_cells() -> None:
    df = pd.DataFrame({
        FC.start_point: ["Alpha"],
        FC.end_point: ["Beta"],
        FC.company: ["CO"],
        FC.effective_from: ["2030-01-01"],
        FC.effective_to: ["2030-12-31"],
        FC.sea_20dc: ["1,500"],
        FC.sea_40hc: [2000.0],
        FC.exp: ["abc"],
    })
    warnings: list = []
    out = process_routes_df(df, RouteType.SEA, warnings, FC)
    assert len(out) == 1
    assert ("InvalidCellValues", ((0, FC.sea_20dc), (0, FC.exp)), "SEA") in warnings


def test_process_conversion_percents_warns_and_zeroes_garbage() -> None:
    df = pd.DataFrame({FC.conversation_percents: ["abc", "7%", None]})
    warnings: list = []
    out = process_conversion_percents(df, FC, warnings, "SEA")
    assert out[FC.conversation_percents].tolist() == [0, 7.0, 0]
    assert warnings == [("InvalidCellValues", ((0, FC.conversation_percents),), "SEA")]


def test_process_routes_df_normalizes_is_through() -> None:
    df = pd.DataFrame({
        FC.start_point: ["Alpha"] * 3,
        FC.end_point: ["Beta"] * 3,
        FC.company: ["CO"] * 3,
        FC.effective_from: ["2030-01-01"] * 3,
        FC.effective_to: ["2030-12-31"] * 3,
        FC.sea_20dc: [1000.0] * 3,
        FC.sea_40hc: [None] * 3,
        FC.is_through: ["0", "1", "abc"],
    })
    warnings: list = []
    out = process_routes_df(df, RouteType.SEA, warnings, FC)
    assert out[FC.is_through].tolist() == [False, True, True]
    assert ("InvalidCellValues", ((2, FC.is_through),), "SEA") in warnings


def test_process_routes_df_warns_on_invalid_currency() -> None:
    df = pd.DataFrame({
        FC.start_point: ["Alpha"],
        FC.end_point: ["Beta"],
        FC.company: ["CO"],
        FC.effective_from: ["2030-01-01"],
        FC.effective_to: ["2030-12-31"],
        FC.sea_20dc: [1000.0],
        FC.sea_40hc: [None],
        FC.sea_20dc_currency: ["123"],
    })
    warnings: list = []
    out = process_routes_df(df, RouteType.SEA, warnings, FC)
    assert len(out) == 1
    assert ("InvalidCellValues", ((0, FC.sea_20dc_currency),), "SEA") in warnings


def test_process_routes_df_warns_on_inverted_period() -> None:
    df = pd.DataFrame({
        FC.start_point: ["Alpha"],
        FC.end_point: ["Beta"],
        FC.company: ["CO"],
        FC.effective_from: ["2030-12-31"],
        FC.effective_to: ["2030-01-01"],
        FC.sea_20dc: [1000.0],
        FC.sea_40hc: [None],
    })
    warnings: list = []
    out = process_routes_df(df, RouteType.SEA, warnings, FC)
    assert len(out) == 1
    assert ("InvalidEffectivePeriod", (0,), "SEA") in warnings


def test_create_route_invalid_condition_names_value() -> None:
    row = pd.Series({
        FC.container_transfer_terms: "ZZZ",
        FC.container_shipment_terms: "FOR",
        FC.container_condition: "COC",
    })
    with pytest.raises(InvalidRouteConditionException) as exc_info:
        create_route({}, {}, {}, {}, row, FC, RouteType.SEA)
    assert exc_info.value.condition == "ZZZ"


def test_process_routes_df_missing_company_column_drops_rows() -> None:
    df = pd.DataFrame({
        FC.start_point: ["Alpha"],
        FC.end_point: ["Beta"],
        FC.effective_from: ["2030-01-01"],
        FC.effective_to: ["2030-12-31"],
        FC.sea_20dc: [1000.0],
        FC.sea_40hc: [None],
    })
    warnings: list = []
    out = process_routes_df(df, RouteType.SEA, warnings, FC)
    assert out.empty
    assert any(warning[0] == "MissingRoutesDataException" for warning in warnings)
