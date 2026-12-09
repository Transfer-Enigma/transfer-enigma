import datetime

import pandas as pd
from services.routes_loading.detail.helpers import format_date


def test_format_date_iso_string():
    assert format_date("2026-10-12") == "2026-10-12"


def test_format_date_dd_mm_yyyy():
    assert format_date("31.01.2026") == "2026-01-31"


def test_format_date_dd_mon_yy():
    assert format_date("01-Jan-26") == "2026-01-01"


def test_format_date_dd_mon_ru_uses_current_year():
    expected = f"{datetime.date.today().year}-12-18"
    assert format_date("18.дек") == expected


def test_format_date_timestamp():
    assert format_date(pd.Timestamp("2026-10-12")) == "2026-10-12"


def test_format_date_timestamp_with_time_is_cut():
    assert format_date(pd.Timestamp("2026-11-23 08:15:00")) == "2026-11-23"


def test_format_date_datetime():
    assert format_date(datetime.datetime(2026, 7, 1, 12, 30)) == "2026-07-01"


def test_format_date_date():
    assert format_date(datetime.date(2026, 7, 1)) == "2026-07-01"


def test_format_date_nat_returns_na():
    assert pd.isna(format_date(pd.NaT))


def test_format_date_nan_returns_na():
    assert pd.isna(format_date(float("nan")))


def test_format_date_none_returns_none():
    assert format_date(None) is None


def test_format_date_empty_string_returns_none():
    assert format_date("") is None


def test_format_date_number_returns_none():
    # Excel serial numbers in a date column are not valid dates
    assert format_date(45000) is None


def test_format_date_unknown_format_returns_none():
    assert format_date("не дата") is None
