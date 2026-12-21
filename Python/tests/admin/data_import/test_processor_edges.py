import pandas as pd
from services.routes_loading.processor import (
    process_conversion_percents,
    process_routes_df,
)
from shared.models.upoader_fields_config import DEFAULT_UPLOADER_FIELDS_CONFIG, UploaderFieldsConfig
from shared.orm.route import RouteType

FC = UploaderFieldsConfig.model_validate(DEFAULT_UPLOADER_FIELDS_CONFIG)


def test_conversion_percents_fills_missing_with_zero() -> None:
    df = pd.DataFrame({FC.conversation_percents: [float("nan"), "7%", 5]})
    out = process_conversion_percents(df, FC)
    assert out[FC.conversation_percents].iloc[0] == 0
    assert float(out[FC.conversation_percents].iloc[1]) == 7.0
    assert out[FC.conversation_percents].iloc[2] == 5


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
