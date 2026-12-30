import datetime
import logging

from shared.models.letter import (
    LetterCargoInput,
    LetterPriceInput,
    LetterProfitInput,
    LetterRequest,
    LetterRouteInput,
    LetterSegmentInput,
    LetterServiceInput,
)

logger = logging.getLogger(__name__)


def _rate(rates: dict[str, float], currency: str | None) -> float | None:
    if not currency:
        return None
    return rates.get(currency.strip().upper())


def _convert(amount: float, from_currency: str | None, to_currency: str, rates: dict[str, float]) -> float | None:
    from_rate = _rate(rates, from_currency)
    to_rate = _rate(rates, to_currency)
    if from_rate is None or to_rate is None:
        return None
    return amount * from_rate / to_rate


def _article(segment_type: str | None) -> str | None:
    normalized = (segment_type or "").lower()
    if normalized == "sea":
        return "sea"
    if normalized == "rail":
        return "rail"
    if normalized == "truck":
        return "truck"
    if "sea" in normalized and "rail" in normalized:
        return "sea"
    if "sea" in normalized:
        return "sea"
    if "rail" in normalized:
        return "rail"
    if "truck" in normalized:
        return "truck"
    return None


def _profit_for(article: str | None, request: LetterRequest) -> LetterProfitInput | None:
    profit = {
        "sea": request.sea_profit,
        "rail": request.rail_profit,
        "truck": request.truck_profit,
        "drop": request.drop_profit,
    }.get(article or "")
    if profit is None or not profit.amount:
        return None
    return profit


def _apply_profit(
    value: float,
    currency: str,
    profit: LetterProfitInput,
    rates: dict[str, float],
    unknowns: list[str] | None = None,
) -> float:
    converted = _convert(profit.amount or 0.0, profit.currency, currency, rates)
    if converted is None:
        if unknowns is not None:
            unknowns.append(f"прибыль ({profit.currency})")
        return value
    return value + converted


def _fmt(amount: float) -> str:
    return f"{amount:,.2f}".replace(",", " ")


def _day(value: str | None) -> str | None:
    return value[:10] if value else None


def _component_line(
    label: str,
    price: LetterPriceInput | None,
    value_override: float | None,
    rates: dict[str, float],
    unknowns: list[str],
) -> tuple[str, float | None]:
    if price is None:
        unknowns.append(label)
        return f"{label}: цена не уточнена", None

    value = price.value if value_override is None else value_override
    converted = _convert(value, price.currency, "USD", rates)
    total = converted * (1 + price.conversation_percents / 100) if converted is not None else None
    if total is None:
        unknowns.append(label)

    conv_note = f" (+{price.conversation_percents}% конвертация)" if price.conversation_percents else ""
    line = f"{label}: {_fmt(value)} {price.currency.upper()}{conv_note}"
    return line, total


def _segment_label(segment: LetterSegmentInput, request: LetterRequest) -> str:
    company = "***" if request.hide_counterparties else (segment.company or "—")
    label = f"{(segment.type or '').upper()} {company}: {segment.start} -> {segment.end}"
    if segment.container_substituted and segment.price is not None and segment.price.container_name:
        label += f" (тариф {segment.price.container_name} вместо запрошенного)"
    if segment.arrived_via_alternative_port:
        label += " (через альтернативный порт, трансфер до точки назначения не включён)"
    return label


def _cargo_lines(cargo: LetterCargoInput | None) -> list[str]:
    if cargo is None:
        return []

    sanctions_labels = {
        "sanctioned": "Санкционный",
        "not_sanctioned": "Несанкционный",
        "needs_verification": "Требуется проверка по санкциям",
        "not_checked": "Санкции не проверялись",
    }
    guard_labels = {
        "required": "Требуется охрана",
        "not_required": "Охрана не требуется",
        "needs_clarification": "Охрана: требуется уточнение",
    }

    lines: list[str] = []
    if cargo.sanctions_status:
        text = sanctions_labels.get(cargo.sanctions_status, cargo.sanctions_status)
        if cargo.sanctions_manual:
            text += " (вручную)"
        lines.append(f"Санкции: {text}")
    if cargo.guard_status:
        lines.append(guard_labels.get(cargo.guard_status, cargo.guard_status))
    if cargo.assumption_value is not None:
        currency = cargo.assumption_currency or ""
        lines.append(f"Допущение: цена ниже порога {cargo.assumption_value} {currency}".strip())
    return lines


def _service_suffixes(service: LetterServiceInput) -> list[str]:
    suffixes: list[str] = []
    if service.estimated:
        suffix = "оценка по аналогичному маршруту"
        if service.estimate_source_label:
            suffix += f": {service.estimate_source_label}"
        suffixes.append(suffix)
    if service.rental_default_conversion:
        suffixes.append("конвертация 3% (правило владельца)")
    if service.rental_pickup_mismatch:
        suffix = "точка выдачи отличается"
        if service.rental_pickup_name:
            suffix += f": {service.rental_pickup_name}"
        suffixes.append(suffix)
    if service.deposit_value is not None:
        currency = (service.deposit_currency or "").upper()
        suffixes.append(f"залог {_fmt(service.deposit_value)} {currency} не включён в стоимость")
    return suffixes


def _service_lines(
    route: LetterRouteInput,
    rates: dict[str, float],
    unknowns: list[str],
) -> tuple[list[str], float, list[str]]:
    lines: list[str] = []
    included_names: list[str] = []
    total_usd = 0.0

    for service in route.services:
        if service.included:
            included_names.append(service.name)
            continue
        if not service.checked:
            continue

        if service.price is None or service.currency is None:
            unknowns.append(service.name)
            lines.append(f"- {service.name}: цена не уточнена")
            continue

        price = LetterPriceInput(
            value=service.price, currency=service.currency, conversation_percents=service.conversation_percents
        )
        line, total = _component_line(service.name, price, None, rates, unknowns)
        suffixes = _service_suffixes(service)
        if suffixes:
            line += " [" + "; ".join(suffixes) + "]"
        lines.append(f"- {line}")
        if total is not None:
            total_usd += total

    return lines, total_usd, included_names


def _terms_line(route: LetterRouteInput) -> str | None:
    terms: list[str] = []
    first = route.segments[0] if route.segments else None
    if first is not None and first.effective_from and first.effective_to:
        terms.append(f"срок действия: {_day(first.effective_from)} — {_day(first.effective_to)}")
    timetable = next((segment.timetable for segment in route.segments if segment.timetable), None)
    if timetable:
        terms.append(f"расписание: {timetable}")
    comment = next((segment.comment for segment in route.segments if segment.comment), None)
    if comment:
        terms.append(comment)
    return "Условия: " + "; ".join(terms) if terms else None


def _legs_and_drop_lines(
    route: LetterRouteInput,
    request: LetterRequest,
    rates: dict[str, float],
    unknowns: list[str],
) -> tuple[list[str], float]:
    lines: list[str] = []
    total_usd = 0.0

    for segment in route.segments:
        profit = _profit_for(_article(segment.type), request)
        value = None
        if segment.price is not None and profit is not None:
            value = _apply_profit(segment.price.value, segment.price.currency, profit, rates, unknowns)
        line, total = _component_line(_segment_label(segment, request), segment.price, value, rates, unknowns)
        lines.append(f"- {line}")
        if total is not None:
            total_usd += total

    if route.drop is None:
        lines.append("- Drop-off: включён")
    else:
        drop_profit = _profit_for("drop", request)
        drop_value = (
            _apply_profit(route.drop.value, route.drop.currency, drop_profit, rates, unknowns)
            if drop_profit is not None
            else None
        )
        line, total = _component_line("Drop-off", route.drop, drop_value, rates, unknowns)
        lines.append(f"- {line}")
        if total is not None:
            total_usd += total

    return lines, total_usd


def _build_route_block(
    route: LetterRouteInput,
    index: int,
    request: LetterRequest,
    rates: dict[str, float],
) -> tuple[str, float]:
    unknowns: list[str] = []
    total_usd = 0.0
    lines: list[str] = []

    first = route.segments[0] if route.segments else None
    last = route.segments[-1] if route.segments else None
    title = f"Вариант {index + 1}"
    if first is not None and last is not None:
        title += f": {first.start} -> {last.end}"
    if route.may_be_invalid:
        title += " (может быть неактуален)"
    lines.append(title)

    leg_lines, legs_total = _legs_and_drop_lines(route, request, rates, unknowns)
    lines.extend(leg_lines)
    total_usd += legs_total

    service_lines, services_total, included_names = _service_lines(route, rates, unknowns)
    lines.extend(service_lines)
    total_usd += services_total

    if included_names:
        lines.append(f"Включено в тариф: {', '.join(included_names)}")

    terms_line = _terms_line(route)
    if terms_line:
        lines.append(terms_line)

    if unknowns:
        lines.append(f"Неизвестные суммы ({len(unknowns)}): {', '.join(unknowns)} — итог неполный")
        lines.append(f"Известная часть (расчёт неполный): {_fmt(total_usd)} USD")
    else:
        lines.append(f"Итого по варианту: {_fmt(total_usd)} USD")
    return "\n".join(lines), total_usd


def build_letter(request: LetterRequest, rates: dict[str, float], rates_date: datetime.date) -> str:
    blocks: list[str] = []
    grand_total_usd = 0.0

    for index, route in enumerate(request.routes):
        block, total = _build_route_block(route, index, request, rates)
        blocks.append(block)
        grand_total_usd += total

    cargo_lines = _cargo_lines(request.cargo)
    if cargo_lines:
        blocks.append("\n".join(cargo_lines))

    usd_rate = _rate(rates, "USD")
    if usd_rate is not None:
        total_rub = grand_total_usd * usd_rate
        blocks.append(
            f"Оплата в рублях по курсу ЦБ на {rates_date.isoformat()}: {_fmt(total_rub)} руб."
        )

    return "\n\n".join(blocks)
