import datetime
import re

from services.routes.letter import build_letter
from shared.models.letter import (
    LetterCargoInput,
    LetterPriceInput,
    LetterProfitInput,
    LetterRequest,
    LetterRouteInput,
    LetterSegmentInput,
    LetterServiceInput,
)

RATES = {"USD": 90.0, "RUB": 1.0, "EUR": 100.0}
RATES_DATE = datetime.date(2026, 12, 18)


def _request(hide: bool = False) -> LetterRequest:
    route = LetterRouteInput(
        segments=[
            LetterSegmentInput(
                type="SEA", company="Maersk", start="Shanghai", end="Vladivostok",
                effective_from="2026-12-01T00:00:00", effective_to="2026-12-31T00:00:00",
                timetable="weekly",
                price=LetterPriceInput(value=1000.0, currency="USD"),
            ),
            LetterSegmentInput(
                type="RAIL", company="RailCo", start="Vladivostok", end="Moscow",
                price=LetterPriceInput(value=9000.0, currency="RUB"),
            ),
        ],
        drop=LetterPriceInput(value=500.0, currency="USD"),
        services=[
            LetterServiceInput(name="Документы", price=10.0, currency="USD"),
            LetterServiceInput(name="Включённая услуга", price=999.0, currency="USD", included=True),
            LetterServiceInput(name="Неизвестная услуга", price=None, currency=None),
            LetterServiceInput(
                name="Оценка", price=20.0, currency="USD", estimated=True,
                estimate_source_label="RailCo, A -> B",
            ),
            LetterServiceInput(
                name="Аренда контейнера (SOC)", price=100.0, currency="USD",
                is_rental=True, deposit_value=1000.0, deposit_currency="USD",
                rental_default_conversion=True,
            ),
        ],
    )
    return LetterRequest(
        routes=[route],
        sea_profit=LetterProfitInput(amount=100.0, currency="USD"),
        drop_profit=LetterProfitInput(amount=50.0, currency="USD"),
        hide_counterparties=hide,
        cargo=LetterCargoInput(
            sanctions_status="needs_verification",
            guard_status="required",
            assumption_value=1000.0,
            assumption_currency="USD",
        ),
    )


def test_letter_applies_profit_only_to_copy_and_totals_in_usd():
    letter = build_letter(_request(), RATES, RATES_DATE)

    # sea 1000+100 profit, rail 9000 RUB = 100 USD, drop 500+50, services 10 + 20 + 100 rental
    # included 999 excluded, unknown adds nothing
    assert "1 880.00 USD" in letter
    assert "Оплата в рублях по курсу ЦБ на 2026-12-18" in letter
    assert "Включено в тариф: Включённая услуга" in letter
    assert "Неизвестные суммы" in letter
    assert "Неизвестная услуга" in letter
    assert "оценка по аналогичному маршруту" in letter
    assert "залог 1 000.00 USD не включён в стоимость" in letter
    assert "Допущение: цена ниже порога 1000.0 USD" in letter
    assert "прибыл" not in letter.lower()


def test_letter_hides_counterparty_names_without_changing_totals():
    visible = build_letter(_request(hide=False), RATES, RATES_DATE)
    hidden = build_letter(_request(hide=True), RATES, RATES_DATE)

    assert "Maersk" in visible
    assert "Maersk" not in hidden
    assert "***" in hidden
    total_pattern = r"(?:Итого по варианту|Известная часть \(расчёт неполный\)):\s*(.*)"
    assert re.search(total_pattern, visible).group(1) == re.search(total_pattern, hidden).group(1)


def test_letter_records_unknown_profit_currency_as_unknown():
    request = _request()
    request.sea_profit.currency = "GBP"
    letter = build_letter(request, RATES, RATES_DATE)

    assert "прибыль (GBP)" in letter
    assert "Известная часть (расчёт неполный)" in letter
