import datetime
import logging
import re

import pandas as pd

logger = logging.getLogger(__name__)


def none_filter(x):
    return x if x else None


def parse_price(x) -> tuple[float | int | None, bool]:
    """Parse a price cell.

    Returns (value, invalid): value is None for missing and non-numeric
    cells; invalid is True only for non-empty cells that are not
    numbers (missing and placeholder cells are not invalid).
    """
    if isinstance(x, (float, int)):
        return x, False
    if x is None:
        return None, False
    if isinstance(x, str):
        cleaned = x.replace(" ", "").replace("$", "").replace("\xa0", "")
        if not cleaned or cleaned in ("-", "/"):
            return None, False
        try:
            return float(cleaned), False
        except ValueError:
            return None, True
    return None, True


def price_filter(x):
    return parse_price(x)[0]


def is_invalid_currency(value) -> bool:
    if value is None or (isinstance(value, float) and pd.isna(value)):
        return False
    text = str(value).strip().upper()
    return bool(text) and re.fullmatch(r"[A-ZА-Я]{2,4}", text) is None


def parse_is_through(value) -> tuple[bool, bool]:
    """Normalize an is_through cell.

    Returns (value, invalid): missing cells default to True without
    being invalid; unrecognized non-empty values are invalid and also
    default to True.
    """
    if isinstance(value, bool):
        return value, False
    if isinstance(value, (int, float)):
        if pd.isna(value):
            return True, False
        if value == 1:
            return True, False
        if value == 0:
            return False, False
        return True, True
    if isinstance(value, str):
        text = value.strip().lower()
        if text in ("1", "true"):
            return True, False
        if text in ("0", "false"):
            return False, False
        if not text:
            return True, False
    return True, True


def iso_date(value: str | datetime.date | datetime.datetime) -> str:
    if isinstance(value, str):
        return value
    if isinstance(value, datetime.datetime):
        return value.date().isoformat()
    return value.isoformat()


def nan_to_none_mapper(x):
    return None if pd.isna(x) else x


def format_date(date_str, try_another_variants=True):  # noqa: C901
    if pd.isna(date_str):
        return date_str

    # Excel date cells are read by pandas as datetime/Timestamp objects (file upload path),
    # while Google Sheets values come as strings. Normalize real dates to "YYYY-MM-DD".
    if isinstance(date_str, datetime.datetime):
        return date_str.date().isoformat()
    if isinstance(date_str, datetime.date):
        return date_str.isoformat()

    try:
        datetime.date.fromisoformat(date_str)
        return date_str
    except (ValueError, TypeError):
        pass

    ru_month_map = {
        "янв": "01", "фев": "02", "мар": "03", "апр": "04",
        "май": "05", "июн": "06", "июл": "07", "авг": "08",
        "сен": "09", "окт": "10", "ноя": "11", "дек": "12"
    }
    en_month_map = {
        "jan": "01", "feb": "02", "mar": "03", "apr": "04",
        "may": "05", "jun": "06", "jul": "07", "aug": "08",
        "sep": "09", "oct": "10", "nov": "11", "dec": "12"
    }

    try:
        if not isinstance(date_str, str):
            date_str = str(date_str)

        date_str = date_str.replace(" ", "")

        if not date_str or date_str in ["nan", "none", "null", ""]:
            return None

        # 01-Jan-26 (DD-Mon-YY)
        if re.match(r"^\d{1,2}-[A-Za-z]{3}-\d{2}$", date_str, re.IGNORECASE):
            try:
                parts = date_str.split("-")
                day = parts[0].zfill(2)
                month_str = parts[1].lower()
                year_short = parts[2]

                month = en_month_map.get(month_str[:3]) or ru_month_map.get(month_str[:3])
                if not month:
                    raise ValueError(f"Unknown month: {month_str}")

                year_int = int(year_short)
                if year_int < 30:
                    year = f"20{year_short}"
                else:
                    year = f"19{year_short}"

                return f"{year}-{month}-{day}"

            except Exception as e:
                logger.warning("Date parsing: '%s' — %s", date_str, e)
                return None

        # 31.01.2026 (DD.MM.YYYY)
        elif re.match(r"^\d{1,2}\.\d{1,2}\.\d{4}$", date_str):
            try:
                day, month, year = date_str.split(".")
                return f"{year}-{month.zfill(2)}-{day.zfill(2)}"
            except Exception as e:
                logger.warning("Date parsing: '%s' — %s", date_str, e)
                return None

        # 18.дек (DD.Mon) (current year)
        elif re.match(r"^\d{1,2}\.[A-Za-zа-яА-Я]{3}$", date_str, re.IGNORECASE):
            try:
                parts = date_str.split(".")
                day = parts[0].zfill(2)
                month_str = parts[1].lower()

                month = ru_month_map.get(month_str[:3]) or en_month_map.get(month_str[:3])

                if not month:
                    raise ValueError(f"Unknown month in '{date_str}'")

                current_year = datetime.date.today().year

                return f"{current_year}-{month}-{day}"

            except Exception as e:
                logger.warning("Date parsing: '%s' — %s", date_str, e)
                return None

        else:
            logger.warning("Date parsing: unknown format '%s'", date_str)
            if not try_another_variants:
                return None

            # Try process date with an error
            return (
                # RU -> EN
                format_date(date_str.replace("а", "a").replace("А", "A"), False)
                # EN -> RU
                or format_date(date_str.replace("a", "а").replace("A", "А"), False)
            )

    except Exception as e:
        logger.error("Date parsing failed: '%s' — %s", date_str, e)
        return None
