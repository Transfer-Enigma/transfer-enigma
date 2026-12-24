import datetime
from unittest.mock import AsyncMock, patch

from fastapi.testclient import TestClient

import pytest
from entrypoints.vk_bot import main as vk_main
from entrypoints.vk_bot.dialogue import (
    BotDialog,
    missing_fields,
    parse_message,
    parse_profit_command,
)
from shared.models.letter import LetterProfitInput
from shared.models.route_entities import (
    ContainerItem,
    PriceItem,
    RouteResult,
    RouteSegment,
    ServiceItem,
)

TODAY = datetime.date(2026, 12, 18)


def test_parse_labelled_message():
    parsed = parse_message(
        "откуда Alpha куда Beta контейнер 40DC вес 20т дата 2026-12-20 коды 8504, 2701",
        TODAY,
    )

    assert parsed.origin_query == "Alpha"
    assert parsed.destination_query == "Beta"
    assert parsed.container_type == "40DC"
    assert parsed.cargo_weight == 20.0
    assert parsed.dispatch_date == "2026-12-20"
    assert parsed.cargo_codes == ["8504", "2701"]


def test_parse_weight_in_kilograms_and_skip_date():
    parsed = parse_message("вес 500 кг, пропустить", TODAY)

    assert parsed.cargo_weight == 0.5
    assert parsed.skip_date is True


def test_parse_profit_command():
    updates = parse_profit_command("/profit sea=100usd rail=50rub")

    assert updates == {"sea": (100.0, "USD"), "rail": (50.0, "RUB")}


def test_parse_option_phrases():
    parsed = parse_message("до двери, через альтернативные порты, аренда soc 15 дней", TODAY)

    assert parsed.door_delivery is True
    assert parsed.via_alternative_ports is True
    assert parsed.container_rental is True
    assert parsed.rental_usage_days == 15


def test_missing_fields_and_summary():
    dialog = BotDialog()

    assert len(missing_fields(dialog)) == 5


def _fake_route() -> RouteResult:
    segment = RouteSegment(
        id=1,
        company="Co",
        type="SEA",
        effectiveFrom=datetime.date(2026, 12, 1),
        effectiveTo=datetime.date(2026, 12, 31),
        startPointCountry="CN",
        startPointName="Alpha",
        endPointCountry="RU",
        endPointName="Beta",
        prices=[
            PriceItem(
                container=ContainerItem(id=1, type="DC", size=20, name="20DC"),
                value=1000.0,
                currency="USD",
            )
        ],
    )
    return RouteResult(segments=[segment])


@pytest.mark.asyncio
async def test_dialogue_flow_to_letter():
    stored: dict[int, BotDialog] = {}

    async def fake_load(user_id: int) -> BotDialog:
        return stored.get(user_id) or BotDialog()

    async def fake_save(user_id: int, dialog: BotDialog) -> None:
        stored[user_id] = dialog

    async def fake_resolve(query: str, dispatch_date, kind: str, departure_ids=([], [])):
        if "alpha" in query.lower():
            return [1], [], "Alpha"
        if "beta" in query.lower():
            return [2], [], "Beta"
        return None

    async def fake_calculate(request):
        return [_fake_route()], []

    async def fake_rates(dt_now=None):
        return {"USD": 90.0, "RUB": 1.0}, TODAY

    async def fake_profits(user_id: int):
        return {article: LetterProfitInput() for article in ("sea", "rail", "drop", "truck")}

    with (
        patch.object(vk_main, "_load_dialog", fake_load),
        patch.object(vk_main, "_save_dialog", fake_save),
        patch.object(vk_main, "_resolve_point", fake_resolve),
        patch.object(vk_main, "calculate_routes", fake_calculate),
        patch.object(vk_main, "get_rates", fake_rates),
        patch.object(vk_main, "_load_user_profits", fake_profits),
    ):
        first = await vk_main.handle_message(42, "откуда Alpha куда Beta контейнер 20DC вес 20т дата 2026-12-20")
        assert "Напишите «да»" in first

        second = await vk_main.handle_message(42, "да")
        assert "Вот варианты" in second
        assert "Alpha -> Beta" in second

        third = await vk_main.handle_message(42, "1")
        assert "Вариант 1" in third
        assert "Оплата в рублях по курсу ЦБ" in third


@pytest.mark.asyncio
async def test_group_chat_messages_are_ignored():
    send = AsyncMock()
    with patch.object(vk_main, "_send_vk_message", send):
        await vk_main._process_and_reply(from_id=5, peer_id=999, text="куда Beta")

    send.assert_not_awaited()


@pytest.mark.asyncio
async def test_disallowed_user_gets_refusal():
    send = AsyncMock()
    with (
        patch.object(vk_main, "_send_vk_message", send),
        patch.object(vk_main, "_allowed_user_ids", return_value={1}),
    ):
        await vk_main._process_and_reply(from_id=2, peer_id=2, text="привет")

    send.assert_awaited_once()
    assert "ограничен" in send.await_args.args[1]


def test_webhook_confirmation_and_message_flow():
    client = TestClient(vk_main.app)
    send = AsyncMock()
    handled = AsyncMock(return_value="ответ бота")

    with (
        patch.object(vk_main, "_send_vk_message", send),
        patch.object(vk_main, "handle_message", handled),
        patch.object(vk_main, "_allowed_user_ids", return_value=set()),
        patch.object(vk_main, "get_settings", return_value=type("S", (), {
            "VK_BOT_SECRET": "",
            "VK_BOT_CONFIRMATION_CODE": "confirm42",
        })()),
    ):
        confirmation = client.post("/vk/callback", json={"type": "confirmation", "group_id": 1})
        assert confirmation.text == "confirm42"

        response = client.post("/vk/callback", json={
            "type": "message_new",
            "object": {"message": {"from_id": 42, "peer_id": 42, "text": "привет"}},
        })
        assert response.text == "ok"
        handled.assert_awaited_once_with(42, "привет")
        send.assert_awaited_once_with(42, "ответ бота")


def test_format_candidates_ranks_complete_before_incomplete():
    cheap_incomplete = _fake_route()
    cheap_incomplete.segments[0].id = 2
    cheap_incomplete.segments[0].prices[0].value = 100.0
    cheap_incomplete.services.append(
        ServiceItem(segment_id=2, name="Svc", description="", price=None, currency=None, checked=True)
    )
    complete_expensive = _fake_route()

    _text, ranked = vk_main._format_candidates([cheap_incomplete, complete_expensive], {"USD": 1.0})

    assert ranked[0] is complete_expensive
