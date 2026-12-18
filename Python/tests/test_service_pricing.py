from types import SimpleNamespace

from data.fesco.api_client.transformers.routes import transform_service
from data.internal.aggregators.containers import search_container_ids
from data.internal.aggregators.transformers.routes import transform_routes
from services.routes_loading.detail.uploader import create_route_service

from .factories import (
    CompanyFactory,
    ContainerFactory,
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


def test_search_container_ids_above_boundary_picks_upper_bucket():
    assert search_container_ids(_containers(), 24.5, "20DC") == [2]
    assert search_container_ids(_containers(), 28, "20DC") == [2]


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

    (result,) = transform_routes([([route], False)])

    (service,) = result.services
    assert service.price is None
    assert service.currency is None
    assert service.conversation_percents == 2.5
    assert service.included is False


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
