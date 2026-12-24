"""VK bot entrypoint: dialogue-driven route calculation over the VK Callback API."""

import datetime
import json
import logging
import random
from contextlib import asynccontextmanager, suppress
from typing import Any

from fastapi import BackgroundTasks, FastAPI, HTTPException
from fastapi.responses import PlainTextResponse

import aiohttp
from entrypoints.user.schemas.form_requests import CalculateFormRequest
from entrypoints.vk_bot.dialogue import (
    BotDialog,
    missing_fields,
    parse_message,
    parse_profit_command,
    summary,
)
from services.points.fetch import fetch_departure_points, fetch_destination_points
from services.rates.get import get_rates
from services.routes.calculation import calculate_routes
from services.routes.cargo import compute_cargo_check
from services.routes.letter import build_letter
from shared.config import get_settings
from shared.database import get_database
from shared.logger import setup_logging
from shared.models.letter import (
    LetterCargoInput,
    LetterPriceInput,
    LetterProfitInput,
    LetterRequest,
    LetterRouteInput,
    LetterSegmentInput,
    LetterServiceInput,
)
from shared.models.route_entities import RouteResult
from shared.orm.vk_bot_user import VkBotUserModel
from shared.redis_client import get_redis, get_redis_client
from sqlalchemy import select

logger = logging.getLogger(__name__)

STATE_TTL_SECONDS = 3600
MAX_CANDIDATES_SHOWN = 7

HELP_TEXT = (
    "Калькулятор маршрутов.\n"
    "Напишите одной строкой, например: откуда Владивосток куда Москва "
    "контейнер 20DC вес 20т дата 2026-12-20 коды 8504\n"
    "Или отвечайте на вопросы по шагам: город отправления, город назначения, "
    "контейнер (20DC/40DC/40HC), вес в тоннах, дата (или «пропустить»).\n"
    "Опции словами в сообщении: «до двери», «через альтернативные порты», "
    "«аренда soc» и срок аренды, например «аренда 15 дней».\n"
    "Команды: /profit sea=100usd rail=50rub drop=20usd truck=30rub — прибыль "
    "для письма по статьям; /start — сначала; /help — справка."
)


def _allowed_user_ids() -> set[int]:
    raw = get_settings().VK_BOT_ALLOWED_USER_IDS or ""
    return {int(part) for part in raw.split(",") if part.strip().isdigit()}


async def _load_dialog(user_id: int) -> BotDialog:
    raw = await get_redis().get(f"vk_bot:dialog:{user_id}")
    return BotDialog.from_dict(json.loads(raw)) if raw else BotDialog()


async def _save_dialog(user_id: int, dialog: BotDialog) -> None:
    await get_redis().set(f"vk_bot:dialog:{user_id}", json.dumps(dialog.to_dict()), ex=STATE_TTL_SECONDS)


async def _resolve_point(
    query: str,
    dispatch_date: datetime.date,
    kind: str,
    departure_ids: tuple[list[int], list[str]] = ([], []),
) -> tuple[list[int], list[str], str] | None:
    if kind == "origin":
        points, _errors = await fetch_departure_points(dispatch_date, is_demo=False)
    else:
        points, _errors = await fetch_destination_points(dispatch_date, departure_ids, is_demo=False)

    needle = query.strip().lower()
    if not needle:
        return None

    best = None
    best_name = ""
    best_length = -1
    for point in points:
        names = [translation.name for translation in point.translates.values()]
        for port in point.ports:
            names.extend(translation.name for translation in port.translates.values() if translation is not None)
        for synonyms in point.synonyms.values():
            names.extend(synonyms)
        for name in names:
            lowered = name.lower()
            if lowered and (lowered in needle or needle in lowered) and len(name) > best_length:
                best = point
                best_name = name
                best_length = len(name)

    if best is None:
        return None

    internal_ids = set(best.ids)
    external_ids = set(best.external_ids)
    for port in best.ports:
        internal_ids.update(port.ids)
        external_ids.update(port.external_ids)
    display_name = next(iter(best.translates.values())).name if best.translates else best_name
    return sorted(internal_ids), sorted(external_ids), display_name


def _dialog_date(dialog: BotDialog) -> datetime.date:
    if dialog.dispatch_date:
        with suppress(ValueError):
            return datetime.date.fromisoformat(dialog.dispatch_date)
    return datetime.date.today()


async def _load_user_profits(user_id: int) -> dict[str, LetterProfitInput]:
    async with get_database().session_context() as session:
        row = (
            await session.execute(select(VkBotUserModel).where(VkBotUserModel.vk_user_id == user_id))
        ).scalar_one_or_none()

    def _profit(value: float | None, currency: str | None) -> LetterProfitInput:
        return LetterProfitInput(amount=value, currency=currency or "USD")

    if row is None:
        return {article: LetterProfitInput() for article in ("sea", "rail", "drop", "truck")}
    return {
        "sea": _profit(row.sea_profit, row.sea_profit_currency),
        "rail": _profit(row.rail_profit, row.rail_profit_currency),
        "drop": _profit(row.drop_profit, row.drop_profit_currency),
        "truck": _profit(row.truck_profit, row.truck_profit_currency),
    }


async def _save_user_profits(user_id: int, updates: dict[str, tuple[float, str]]) -> None:
    async with get_database().session_context() as session:
        row = (
            await session.execute(select(VkBotUserModel).where(VkBotUserModel.vk_user_id == user_id))
        ).scalar_one_or_none()
        if row is None:
            row = VkBotUserModel(vk_user_id=user_id)
            session.add(row)
            await session.flush()
        for article, (amount, currency) in updates.items():
            setattr(row, f"{article}_profit", amount)
            setattr(row, f"{article}_profit_currency", currency)


def _convert(amount: float, currency: str | None, percents: float, rates: dict[str, float]) -> float | None:
    if not currency:
        return None
    from_rate = rates.get(currency.strip().upper())
    usd_rate = rates.get("USD")
    if from_rate is None or usd_rate is None:
        return None
    return amount * from_rate / usd_rate * (1 + percents / 100)


def _route_total(route: RouteResult, rates: dict[str, float]) -> tuple[float | None, bool]:
    total = 0.0
    complete = True
    for segment in route.segments:
        if not segment.prices:
            complete = False
            continue
        price = segment.prices[0]
        converted = _convert(price.value, price.currency, price.conversation_percents, rates)
        if converted is None:
            complete = False
        else:
            total += converted
    if route.drop is not None:
        converted = _convert(route.drop.price, route.drop.currency, route.drop.conversation_percents, rates)
        if converted is None:
            complete = False
        else:
            total += converted
    for service in route.services:
        if not service.checked or service.included:
            continue
        if service.price is None or service.currency is None:
            complete = False
            continue
        converted = _convert(service.price, service.currency, service.conversation_percents, rates)
        if converted is None:
            complete = False
        else:
            total += converted
    return (total if complete or total else total), complete


def _group_key(route: RouteResult) -> tuple:
    segment_key = tuple(
        (
            segment.id,
            segment.prices[0].value if segment.prices else None,
            segment.prices[0].currency if segment.prices else None,
        )
        for segment in route.segments
    )
    drop_key = (route.drop.price, route.drop.currency) if route.drop is not None else None
    return segment_key, drop_key


def _format_candidates(candidates: list[RouteResult], rates: dict[str, float]) -> tuple[str, list[RouteResult]]:
    groups: dict[tuple, RouteResult] = {}
    for route in candidates:
        groups.setdefault(_group_key(route), route)

    def _rank(route: RouteResult) -> tuple[bool, bool, float]:
        total, complete = _route_total(route, rates)
        return (not complete, total is None, total or float("inf"))

    ranked = sorted(groups.values(), key=_rank)
    lines = ["Вот варианты (выберите номер для письма):"]
    for number, route in enumerate(ranked[:MAX_CANDIDATES_SHOWN], start=1):
        total, complete = _route_total(route, rates)
        chain = " -> ".join(
            [route.segments[0].startPointName] + [segment.endPointName for segment in route.segments]
        ) if route.segments else "—"
        total_text = f"{total:,.0f} USD".replace(",", " ") if total is not None else "нет цены"
        completeness = "полный" if complete else "неполный"
        lines.append(f"{number}) {chain} — {total_text} ({completeness})")
    if len(ranked) > MAX_CANDIDATES_SHOWN:
        hidden_count = len(ranked) - MAX_CANDIDATES_SHOWN
        lines.append(f"И ещё похожих/альтернативных групп: {hidden_count} (показаны самые дешёвые)")
    return "\n".join(lines), ranked


def _to_letter_route(route: RouteResult) -> LetterRouteInput:
    segments: list[LetterSegmentInput] = []
    for segment in route.segments:
        price = None
        if segment.prices:
            first = segment.prices[0]
            price = LetterPriceInput(
                value=first.value,
                currency=first.currency,
                conversation_percents=first.conversation_percents,
                container_name=first.container.name if first.container else None,
                container_type=first.container.type if first.container else None,
            )
        segments.append(
            LetterSegmentInput(
                type=segment.type,
                company=segment.company,
                start=segment.startPointName,
                end=segment.endPointName,
                effective_from=str(segment.effectiveFrom),
                effective_to=str(segment.effectiveTo),
                timetable=segment.timetable,
                comment=segment.comment,
                container_substituted=segment.container_substituted,
                arrived_via_alternative_port=segment.arrived_via_alternative_port,
                price=price,
            )
        )

    drop = None
    if route.drop is not None:
        drop = LetterPriceInput(
            value=route.drop.price,
            currency=route.drop.currency,
            conversation_percents=route.drop.conversation_percents,
        )

    services = [
        LetterServiceInput(
            name=service.name,
            price=service.price,
            currency=service.currency,
            conversation_percents=service.conversation_percents,
            checked=service.checked,
            included=service.included,
            estimated=service.estimated,
            estimate_source_label=service.estimate_source_label,
            is_rental=service.is_rental,
            deposit_value=service.deposit_value,
            deposit_currency=service.deposit_currency,
            rental_default_conversion=service.rental_default_conversion,
            rental_pickup_mismatch=service.rental_pickup_mismatch,
            rental_pickup_name=service.rental_pickup_name,
        )
        for service in route.services
    ]
    return LetterRouteInput(segments=segments, drop=drop, may_be_invalid=route.may_be_invalid, services=services)


async def _run_calculation(dialog: BotDialog) -> list[RouteResult]:
    request = CalculateFormRequest(
        dispatchDate=_dialog_date(dialog),
        departureInternalIds=dialog.origin_internal_ids,
        destinationInternalIds=dialog.destination_internal_ids,
        departureExternalIds=dialog.origin_external_ids,
        destinationExternalIds=dialog.destination_external_ids,
        cargoWeight=dialog.cargo_weight or 0,
        containerType=dialog.container_type or "20DC",
        cargoCodes=dialog.cargo_codes,
        sanctionsMode="by_code",
        tailTruck=dialog.door_delivery,
        viaAlternativePorts=dialog.via_alternative_ports,
        containerRental=dialog.container_rental,
        rentalUsageDays=dialog.rental_usage_days,
    )
    routes, _errors = await calculate_routes(request)
    return routes


async def _apply_labelled_points(dialog: BotDialog, text: str, parsed, fetch_date) -> list[str]:
    notes: list[str] = []
    departure_ids = (dialog.origin_internal_ids, dialog.origin_external_ids)

    if parsed.origin_query:
        resolved = await _resolve_point(parsed.origin_query, fetch_date, "origin")
        if resolved:
            dialog.origin_internal_ids, dialog.origin_external_ids, dialog.origin_name = resolved
        else:
            notes.append(f"Не нашёл пункт отправления: {parsed.origin_query}")
    if parsed.destination_query:
        resolved = await _resolve_point(parsed.destination_query, fetch_date, "destination", departure_ids)
        if resolved:
            dialog.destination_internal_ids, dialog.destination_external_ids, dialog.destination_name = resolved
        else:
            notes.append(f"Не нашёл пункт назначения: {parsed.destination_query}")

    if not dialog.origin_name and not parsed.origin_query:
        resolved = await _resolve_point(text, fetch_date, "origin")
        if resolved:
            dialog.origin_internal_ids, dialog.origin_external_ids, dialog.origin_name = resolved
    if not dialog.destination_name and not parsed.destination_query:
        remainder = text.replace(dialog.origin_name, " ") if dialog.origin_name else text
        departure_ids = (dialog.origin_internal_ids, dialog.origin_external_ids)
        resolved = await _resolve_point(remainder, fetch_date, "destination", departure_ids)
        if resolved and resolved[2] != dialog.origin_name:
            dialog.destination_internal_ids, dialog.destination_external_ids, dialog.destination_name = resolved
    return notes


def _apply_scalar_fields(dialog: BotDialog, parsed) -> None:
    if parsed.container_type:
        dialog.container_type = parsed.container_type
    if parsed.cargo_weight is not None:
        dialog.cargo_weight = parsed.cargo_weight
    if parsed.dispatch_date:
        dialog.dispatch_date = parsed.dispatch_date
    elif parsed.skip_date:
        dialog.dispatch_date = (datetime.date.today() + datetime.timedelta(days=1)).isoformat()
    if parsed.cargo_codes is not None:
        dialog.cargo_codes = parsed.cargo_codes
    if parsed.door_delivery is not None:
        dialog.door_delivery = parsed.door_delivery
    if parsed.via_alternative_ports is not None:
        dialog.via_alternative_ports = parsed.via_alternative_ports
    if parsed.container_rental is not None:
        dialog.container_rental = parsed.container_rental
    if parsed.rental_usage_days is not None:
        dialog.rental_usage_days = parsed.rental_usage_days


async def _apply_text_fields(dialog: BotDialog, text: str, parsed) -> list[str]:
    notes = await _apply_labelled_points(dialog, text, parsed, _dialog_date(dialog))
    _apply_scalar_fields(dialog, parsed)
    return notes


async def _letter_reply(user_id: int, dialog: BotDialog, selection: list[int]) -> str:
    chosen = [
        RouteResult.model_validate(dialog.candidates[number - 1])
        for number in selection
        if 1 <= number <= len(dialog.candidates)
    ]
    if not chosen:
        return f"Номера вне диапазона. Выберите вариант от 1 до {len(dialog.candidates)}."

    profits = await _load_user_profits(user_id)
    cargo_input = None
    if dialog.cargo_codes:
        cargo_check = await compute_cargo_check(dialog.cargo_codes, "by_code")
        cargo_input = LetterCargoInput(
            sanctions_status=cargo_check.sanctions_status,
            sanctions_manual=cargo_check.sanctions_manual,
            guard_status=cargo_check.guard_status,
            assumption_value=cargo_check.assumption_value,
            assumption_currency=cargo_check.assumption_currency,
        )
    rates, rates_date = await get_rates()
    letter_request = LetterRequest(
        routes=[_to_letter_route(route) for route in chosen],
        sea_profit=profits["sea"],
        rail_profit=profits["rail"],
        drop_profit=profits["drop"],
        truck_profit=profits["truck"],
        cargo=cargo_input,
    )
    letter = build_letter(letter_request, {key.upper(): value for key, value in rates.items()}, rates_date)
    await _save_dialog(user_id, BotDialog())
    return letter[:4000]


async def handle_message(user_id: int, text: str) -> str:
    if text.strip().lower().startswith("/help"):
        return HELP_TEXT

    profit_updates = parse_profit_command(text)
    if profit_updates is not None:
        await _save_user_profits(user_id, profit_updates)
        saved = ", ".join(
            f"{article}={amount:g} {currency}" for article, (amount, currency) in profit_updates.items()
        )
        return f"Прибыль для писем сохранена: {saved}"

    if text.strip().lower().startswith("/profit"):
        return "Формат: /profit sea=100usd rail=50rub drop=20usd truck=30rub"

    dialog = await _load_dialog(user_id)
    parsed = parse_message(text, datetime.date.today())

    if parsed.cancelled:
        await _save_dialog(user_id, BotDialog())
        return HELP_TEXT

    if dialog.stage == "results" and parsed.selection:
        return await _letter_reply(user_id, dialog, parsed.selection)

    notes = await _apply_text_fields(dialog, text, parsed)

    if dialog.stage == "confirming" and parsed.confirmed and not missing_fields(dialog):
        routes = await _run_calculation(dialog)
        if not routes:
            dialog.stage = "collecting"
            await _save_dialog(user_id, dialog)
            return "Маршруты не найдены. Уточните параметры или напишите /start."
        rates, _rates_date = await get_rates()
        text_rows, ranked = _format_candidates(routes, {key.upper(): value for key, value in rates.items()})
        dialog.candidates = [route.model_dump(mode="json") for route in ranked]
        dialog.stage = "results"
        await _save_dialog(user_id, dialog)
        return text_rows

    missing = missing_fields(dialog)
    if missing:
        dialog.stage = "collecting"
        await _save_dialog(user_id, dialog)
        prefix = ("\n".join(notes) + "\n") if notes else ""
        return f"{prefix}Не хватает: {missing[0]}. Текущее: {summary(dialog).splitlines()[0]}"

    dialog.stage = "confirming"
    await _save_dialog(user_id, dialog)
    prefix = ("\n".join(notes) + "\n") if notes else ""
    return f"{prefix}{summary(dialog)}\n\nНапишите «да» для расчёта или уточните параметры."


async def _send_vk_message(peer_id: int, text: str) -> None:
    token = get_settings().VK_BOT_TOKEN
    if not token:
        logger.warning("VK_BOT_TOKEN is not configured; cannot send a reply")
        return
    async with aiohttp.ClientSession() as session:
        await session.post(
            "https://api.vk.com/method/messages.send",
            data={
                "access_token": token,
                "v": "5.131",
                "peer_id": peer_id,
                "message": text[:4000],
                "random_id": random.randint(1, 2**31 - 1),
            },
        )


async def _process_and_reply(from_id: int, peer_id: int, text: str) -> None:
    if peer_id != from_id:
        return

    allowed = _allowed_user_ids()
    if allowed and from_id not in allowed:
        await _send_vk_message(peer_id, "Доступ к боту ограничен.")
        return

    try:
        reply = await handle_message(from_id, text)
    except Exception:
        logger.exception("VK bot dialogue failed for user %s", from_id)
        reply = "Произошла ошибка при расчёте. Попробуйте ещё раз или напишите /start."
    await _send_vk_message(peer_id, reply)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    setup_logging("vk_bot", get_settings().LOG_LEVEL)
    await get_database().init()
    await get_redis_client().init()
    yield
    await get_database().close()
    await get_redis_client().close()


app = FastAPI(title="vk_bot", lifespan=lifespan)


@app.get("/healthz")
async def healthz() -> dict[str, str]:
    return {"status": "ok"}


@app.post("/vk/callback", response_class=PlainTextResponse)
async def vk_callback(payload: dict[str, Any], background_tasks: BackgroundTasks) -> str:
    settings = get_settings()
    if settings.VK_BOT_SECRET and payload.get("secret") != settings.VK_BOT_SECRET:
        raise HTTPException(status_code=403, detail="invalid secret")

    event_type = payload.get("type")
    if event_type == "confirmation":
        return settings.VK_BOT_CONFIRMATION_CODE or "ok"
    if event_type != "message_new":
        return "ok"

    message: dict[str, Any] = payload.get("object", {}).get("message", {})
    from_id = int(message.get("from_id") or 0)
    peer_id = int(message.get("peer_id") or 0)
    text = str(message.get("text") or "")
    if from_id:
        background_tasks.add_task(_process_and_reply, from_id, peer_id, text)
    return "ok"
