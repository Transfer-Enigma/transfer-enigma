import datetime
from types import SimpleNamespace

import pytest
from data.fesco.api_client.transformers.routes import transform_service
from data.internal.aggregators.containers import search_container_ids
from data.internal.aggregators.transformers.routes import transform_routes
from services.routes_loading.detail.uploader import create_route, create_route_service
from shared.exceptions.routes_loading import NoPriceInRouteException
from shared.orm.route import RouteType

from ...factories import (
    CompanyFactory,
    ContainerFactory,
    DropFactory,
    PointFactory,
    PriceFactory,
    RouteFactory,
    ServiceFactory,
    ServicePriceFactory,
)


def _fields_config() -> SimpleNamespace:
    return SimpleNamespace(docs="docs_price", docs_currency="docs_currency")


def test_create_route_service_keeps_explicit_zero_price():
    route = RouteFactory()
    services = {"docs_price": ServiceFactory()}
    row = {"docs_price": 0, "docs_currency": "usd "}

    service_price = create_route_service(route, services, None, "docs", row, _fields_config())

    assert service_price is not None
    assert service_price.price == 0.0
    assert service_price.currency == "USD"


def test_create_route_service_keeps_unknown_price_and_currency():
    route = RouteFactory()
    services = {"docs_price": ServiceFactory()}
    row = {"docs_price": None, "docs_currency": None}

    service_price = create_route_service(route, services, None, "docs", row, _fields_config())

    assert service_price is not None
    assert service_price.price is None
    assert service_price.currency is None


def test_create_route_service_does_not_invent_currency():
    route = RouteFactory()
    services = {"docs_price": ServiceFactory()}
    row = {"docs_price": 100, "docs_currency": None}

    service_price = create_route_service(route, services, None, "docs", row, _fields_config())

    assert service_price is not None
    assert service_price.price == 100.0
    assert service_price.currency is None


def test_create_route_service_whitespace_currency_becomes_none():
    route = RouteFactory()
    services = {"docs_price": ServiceFactory()}
    row = {"docs_price": 100, "docs_currency": " "}

    service_price = create_route_service(route, services, None, "docs", row, _fields_config())

    assert service_price is not None
    assert service_price.price == 100.0
    assert service_price.currency is None


def test_create_route_service_empty_string_price_becomes_none():
    route = RouteFactory()
    services = {"docs_price": ServiceFactory()}

    for empty_price in ("", " "):
        row = {"docs_price": empty_price, "docs_currency": "USD"}
        service_price = create_route_service(route, services, None, "docs", row, _fields_config())
        assert service_price is not None
        assert service_price.price is None
        assert service_price.currency == "USD"


def test_create_route_service_keeps_currency_with_unknown_price():
    route = RouteFactory()
    services = {"docs_price": ServiceFactory()}
    row = {"docs_price": None, "docs_currency": "eur "}

    service_price = create_route_service(route, services, None, "docs", row, _fields_config())

    assert service_price is not None
    assert service_price.price is None
    assert service_price.currency == "EUR"


def _sea_route_fields() -> SimpleNamespace:
    return SimpleNamespace(
        container_transfer_terms="ctt",
        container_shipment_terms="cst",
        container_condition="cc",
        sea_20dc="sea20",
        sea_20dc_currency="sea20_currency",
        sea_40dc="sea40dc",
        sea_40dc_currency="sea40dc_currency",
        sea_40hc="sea40",
        sea_40hc_currency="sea40_currency",
        company="company",
        start_point="start_point",
        end_point="end_point",
        dropp_off_point="dropp_off_point",
        effective_from="effective_from",
        effective_to="effective_to",
        comment="comment",
        timetable="timetable",
        is_through="is_through",
        conversation_percents="conversation_percents",
        services=set(),
        services_with_container={},
    )


def _create_sea_route(sea20, sea40):
    containers = {
        (20, "DC", 0, 24): ContainerFactory(size=20, weight_from=0, weight_to=24),
        (20, "DC", 24, 28): ContainerFactory(size=20, weight_from=24, weight_to=28),
        (40, "DC", 0, 28): ContainerFactory(size=40, weight_from=0, weight_to=28, type="DC"),
        (40, "HC", 0, 28): ContainerFactory(size=40, weight_from=0, weight_to=28, type="HC"),
    }
    companies = {"CO": CompanyFactory(name="CO")}
    points = {
        "alpha": PointFactory(city="Alpha"),
        "beta": PointFactory(city="Beta"),
    }
    row = {
        "ctt": "FIFO",
        "cst": "FOR",
        "cc": "COC",
        "sea20": sea20,
        "sea20_currency": "USD",
        "sea40": sea40,
        "sea40_currency": "USD",
        "company": "CO",
        "start_point": "Alpha",
        "end_point": "Beta",
        "dropp_off_point": None,
        "effective_from": datetime.date(2024, 1, 1),
        "effective_to": datetime.date(2025, 12, 31),
        "comment": None,
        "timetable": None,
        "is_through": 1,
        "conversation_percents": 0,
    }
    return create_route(containers, companies, points, {}, row, _sea_route_fields(), RouteType.SEA)


def test_create_route_empty_string_prices_do_not_create_price_models():
    route = _create_sea_route("", 1000)

    assert len(route.prices) == 1
    assert route.prices[0].value == 1000.0
    assert route.prices[0].container.size == 40


def test_create_route_all_empty_string_prices_raise_no_price():
    with pytest.raises(NoPriceInRouteException):
        _create_sea_route("", " ")


def test_create_route_keeps_explicit_zero_leg_price():
    route = _create_sea_route(0, None)

    assert len(route.prices) == 2
    assert all(price.value == 0 for price in route.prices)


def test_create_route_service_missing_service_returns_none():
    route = RouteFactory()
    row = {"docs_price": 100, "docs_currency": "USD"}

    service_price = create_route_service(route, {}, None, "docs", row, _fields_config())

    assert service_price is None


def _containers() -> list[SimpleNamespace]:
    return [
        SimpleNamespace(id=1, size=20, type="DC", weight_from=0, weight_to=24),
        SimpleNamespace(id=2, size=20, type="DC", weight_from=24, weight_to=28),
        SimpleNamespace(id=3, size=40, type="HC", weight_from=0, weight_to=28),
    ]


def test_search_container_ids_at_shared_boundary_picks_closing_bucket():
    assert search_container_ids(_containers(), 24, "20DC") == [1]


def test_search_container_ids_at_boundary_excludes_upper_bucket():
    # Closing bucket wins at 24t, so a price defined only for the upper bucket is not searched.
    result = search_container_ids(_containers(), 24, "20DC")

    assert 2 not in result
    assert result == [1]


def test_search_container_ids_above_boundary_picks_upper_bucket():
    assert search_container_ids(_containers(), 24.5, "20DC") == [2]
    assert search_container_ids(_containers(), 28, "20DC") == [2]


def test_search_container_ids_returns_all_overlapping_candidates():
    containers = _containers() + [SimpleNamespace(id=4, size=20, weight_from=1, weight_to=30, type="DC")]
    assert search_container_ids(containers, 10, "20DC") == [1, 4]


def test_search_container_ids_at_boundary_keeps_interior_overlapping_candidate():
    containers = _containers() + [SimpleNamespace(id=4, size=20, weight_from=1, weight_to=30, type="DC")]
    assert search_container_ids(containers, 24, "20DC") == [1, 4]


def test_internal_service_carries_leg_conversation_percents_and_unknown_price():
    route = RouteFactory()
    route.id = 1
    route.company = CompanyFactory()
    route.start_point = PointFactory()
    route.end_point = PointFactory()
    price = PriceFactory(conversation_percents=2.5)
    container = ContainerFactory()
    container.id = 1
    price.container = container
    route.prices = [price]
    service_price = ServicePriceFactory(price=None, currency=None)
    service_price.service = ServiceFactory()
    route.services = [service_price]

    (result,) = transform_routes([([route], [], False, False)])

    (service,) = result.services
    assert service.price is None
    assert service.currency is None
    assert service.conversation_percents == 2.5
    assert service.included is False


def _route_with_prices(prices) -> SimpleNamespace:
    route = RouteFactory()
    route.id = 1
    route.company = CompanyFactory()
    route.start_point = PointFactory()
    route.end_point = PointFactory()
    route.prices = prices
    service_price = ServicePriceFactory(price=100.0, currency="RUB")
    service_price.service = ServiceFactory()
    route.services = [service_price]
    return route


def _price_with_container(container_id: int, conversation_percents: float):
    container = ContainerFactory()
    container.id = container_id
    price = PriceFactory(conversation_percents=conversation_percents, container_id=container_id)
    price.container = container
    return price


def test_internal_service_without_prices_has_zero_conversation_percents():
    (result,) = transform_routes([([_route_with_prices([])], [], False, False)])

    (service,) = result.services
    assert service.conversation_percents == 0.0


def test_internal_service_conversation_percents_pick_lowest_container_price():
    prices = [
        _price_with_container(2, 9.0),
        _price_with_container(1, 2.5),
    ]
    (result,) = transform_routes([([_route_with_prices(prices)], [], False, False)])

    (service,) = result.services
    assert service.conversation_percents == 2.5


def test_internal_service_and_drop_carry_container_excluded_from_dump():
    route = RouteFactory()
    route.id = 1
    route.company = CompanyFactory()
    route.start_point = PointFactory()
    route.end_point = PointFactory()
    container = ContainerFactory(size=40, type="hc", weight_from=0, weight_to=28, name="40HC")
    container.id = 7
    price = PriceFactory(conversation_percents=2.5, container_id=container.id)
    price.container = container
    route.prices = [price]

    guard_price = ServicePriceFactory(price=10.0, currency="USD", container_id=container.id)
    guard_price.service = ServiceFactory(name="guard40")
    guard_price.container = container
    general_price = ServicePriceFactory(price=5.0, currency="USD")
    general_price.service = ServiceFactory(name="general")
    general_price.container = None
    route.services = [guard_price, general_price]

    drop = DropFactory(price=50.0, currency="USD")
    drop.container = container

    (result,) = transform_routes([([route], [drop], False, True)])

    guard, general = result.services
    assert guard.container is not None
    assert guard.container.size == 40
    assert guard.container.type == "HC"
    assert general.container is None
    assert "container" not in guard.model_dump()
    assert result.drop is not None
    assert result.drop.container is not None
    assert result.drop.container.type == "HC"
    assert "container" not in result.drop.model_dump()


def _orm_segment(route_type: RouteType, dropp_off_point_id: int | None = None):
    route = RouteFactory(type=route_type, dropp_off_point_id=dropp_off_point_id)
    route.id = 1
    route.company = CompanyFactory()
    route.start_point = PointFactory()
    route.end_point = PointFactory()
    route.prices = []
    route.services = []
    return route


def test_direct_route_without_drop_slot_does_not_require_drop_off():
    (result,) = transform_routes([([_orm_segment(RouteType.RAIL)], [], False, False)])

    assert result.drop is None
    assert result.drop_off_required is False
    assert "drop_off_required" not in result.model_dump()


def test_sea_rail_with_drop_slot_and_no_embedded_point_requires_drop_off():
    sea = _orm_segment(RouteType.SEA)
    rail = _orm_segment(RouteType.RAIL)

    (result,) = transform_routes([([sea, rail], [], False, True)])

    assert result.drop is None
    assert result.drop_off_required is True


def test_sea_rail_with_embedded_drop_off_point_does_not_require_drop_row():
    sea = _orm_segment(RouteType.SEA, dropp_off_point_id=99)
    rail = _orm_segment(RouteType.RAIL)

    (result,) = transform_routes([([sea, rail], [], False, True)])

    assert result.drop is None
    assert result.drop_off_required is False


def test_rail_sea_without_drop_slot_does_not_require_drop_off():
    rail = _orm_segment(RouteType.RAIL)
    sea = _orm_segment(RouteType.SEA, dropp_off_point_id=99)

    (result,) = transform_routes([([rail, sea], [], False, False)])

    assert result.drop is None
    assert result.drop_off_required is False


def test_fesco_service_included_in_main_price_is_not_mandatory():
    service = {
        "SegmentUID": "seg1",
        "ServiceName": "Handling",
        "ContPrice": [{"Currency": "USD", "Price": 10.0, "Quantity": 1}],
        "checked": True,
        "Default": True,
        "InclMainServicePrice": True,
    }

    result = transform_service(service)

    assert result is not None
    assert result.included is True
    assert result.mandatory is False


def test_fesco_service_not_included_keeps_mandatory_default():
    service = {
        "SegmentUID": "seg1",
        "ServiceName": "Handling",
        "ContPrice": [{"Currency": "USD", "Price": 10.0, "Quantity": 1}],
        "checked": True,
        "Default": True,
        "InclMainServicePrice": False,
    }

    result = transform_service(service)

    assert result is not None
    assert result.included is False
    assert result.mandatory is True
