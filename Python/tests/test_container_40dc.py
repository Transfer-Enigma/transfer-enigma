import datetime
from types import SimpleNamespace

import pytest
from data.fesco.api_client.containers import search_container_ids as fesco_search
from data.internal.aggregators.containers import search_container_ids as internal_search
from entrypoints.user.schemas.form_requests import CalculateFormRequest
from pydantic import ValidationError
from services.routes.calculation import prefer_requested_container_prices
from services.routes_loading.detail.uploader import create_route
from shared.models.route_entities import ContainerItem, PriceItem, RouteResult, RouteSegment
from shared.orm.container import ContainerModel, ContainerType
from shared.orm.route import RouteType

from .factories import CompanyFactory, ContainerFactory, PointFactory


def _request(container_type) -> CalculateFormRequest:
    return CalculateFormRequest(
        dispatchDate=datetime.date(2024, 6, 15),
        departureInternalIds=[1],
        destinationInternalIds=[2],
        departureExternalIds=[],
        destinationExternalIds=[],
        cargoWeight=20000,
        containerType=container_type,
    )


def test_request_normalizes_legacy_container_types():
    assert _request("20").containerType == "20DC"
    assert _request("40").containerType == "40HC"
    assert _request("40dc").containerType == "40DC"


def test_request_rejects_unknown_container_type():
    with pytest.raises(ValidationError):
        _request("45HC")


def _containers() -> list[SimpleNamespace]:
    return [
        SimpleNamespace(id=1, size=40, type="DC", weight_from=0, weight_to=28),
        SimpleNamespace(id=2, size=40, type="HC", weight_from=0, weight_to=28),
        SimpleNamespace(id=3, size=20, type="DC", weight_from=0, weight_to=24),
        SimpleNamespace(id=4, size=20, type="DC", weight_from=24, weight_to=28),
    ]


def test_internal_search_prefers_exact_40dc():
    assert internal_search(_containers(), 20, "40DC") == [1]


def test_internal_search_falls_back_to_hc_for_40dc():
    containers = [c for c in _containers() if c.id != 1]
    assert internal_search(containers, 20, "40DC") == [2]


def test_internal_search_no_fallback_for_other_types():
    containers = [SimpleNamespace(id=2, size=40, type="HC", weight_from=0, weight_to=28)]
    assert internal_search(containers, 20, "20DC") == []
    assert internal_search(containers, 20, "40HC") == [2]


def test_fesco_search_prefers_exact_and_falls_back():
    containers = [
        ContainerItem(id="dc", size=40, type="DC", weight_from=0, weight_to=28, name="40DC"),
        ContainerItem(id="hc", size=40, type="HC", weight_from=0, weight_to=28, name="40HC"),
    ]
    assert fesco_search(containers, 20, "40DC") == ["dc"]
    assert fesco_search(containers[1:], 20, "40DC") == ["hc"]
    assert fesco_search(containers, 20, "20DC") == []


def _segment_with_prices(prices: list[PriceItem]) -> RouteSegment:
    return RouteSegment(
        id=1,
        company="Co",
        type="SEA",
        effectiveFrom=datetime.date(2024, 1, 1),
        effectiveTo=datetime.date(2024, 12, 31),
        startPointCountry="CN",
        startPointName="Shanghai",
        endPointCountry="RU",
        endPointName="Vladivostok",
        prices=prices,
    )


def _price(container_type: str, value: float) -> PriceItem:
    return PriceItem(
        container=ContainerItem(id=1, type=container_type, size=40, name=f"40{container_type}"),
        value=value,
        currency="USD",
    )


def test_prefer_requested_keeps_exact_dc_price():
    route = RouteResult(segments=[_segment_with_prices([_price("DC", 100.0), _price("HC", 90.0)])])

    prefer_requested_container_prices([route], "40DC")

    segment = route.segments[0]
    assert [p.value for p in segment.prices] == [100.0]
    assert segment.container_substituted is False


def test_prefer_requested_marks_hc_substitution():
    route = RouteResult(segments=[_segment_with_prices([_price("HC", 90.0)])])

    prefer_requested_container_prices([route], "40DC")

    segment = route.segments[0]
    assert [p.value for p in segment.prices] == [90.0]
    assert segment.container_substituted is True


def _fields_config() -> SimpleNamespace:
    return SimpleNamespace(
        container_transfer_terms="ctt",
        container_shipment_terms="cst",
        container_condition="cc",
        company="company",
        start_point="start",
        end_point="end",
        dropp_off_point="dropp",
        effective_from="from",
        effective_to="to",
        comment="comment",
        timetable="timetable",
        is_through="through",
        conversation_percents="conv",
        sea_20dc="sea20",
        sea_20dc_currency="sea20cur",
        sea_40dc="sea40dc",
        sea_40dc_currency="sea40dccur",
        sea_40hc="sea40hc",
        sea_40hc_currency="sea40hccur",
        rail_20dc24t="rail24",
        rail_20dc24t_currency="rail24cur",
        rail_20dc28t="rail28",
        rail_20dc28t_currency="rail28cur",
        rail_40dc="rail40dc",
        rail_40dc_currency="rail40dccur",
        rail_40hc="rail40hc",
        rail_40hc_currency="rail40hccur",
        truck_20dc="truck20",
        truck_20dc_currency="truck20cur",
        truck_40dc="truck40dc",
        truck_40dc_currency="truck40dccur",
        truck_40hc="truck40hc",
        truck_40hc_currency="truck40hccur",
        services=set(),
        services_with_container={},
    )


def _container(size: int, type_: ContainerType, name: str) -> ContainerModel:
    container = ContainerFactory(size=size, type=type_, name=name)
    container.id = hash(name) % 10000
    return container


def test_create_route_loads_40dc_price():
    containers = {
        (20, "DC", 0, 24): _container(20, ContainerType.DC, "20DC≤24t"),
        (20, "DC", 24, 28): _container(20, ContainerType.DC, "20DC 24-28t"),
        (40, "DC", 0, 28): _container(40, ContainerType.DC, "40DC≤28t"),
        (40, "HC", 0, 28): _container(40, ContainerType.HC, "40HC≤28t"),
    }
    start_point = PointFactory(city="Alpha")
    end_point = PointFactory(city="Beta")
    companies = {"CO": CompanyFactory(name="CO")}
    points = {"alpha": start_point, "beta": end_point}
    row = {
        "ctt": "FIFO",
        "cst": "FOB",
        "cc": "COC",
        "company": "CO",
        "start": "Alpha",
        "end": "Beta",
        "dropp": None,
        "from": datetime.date(2024, 1, 1),
        "to": datetime.date(2024, 12, 31),
        "comment": None,
        "timetable": None,
        "through": 1,
        "conv": 0,
        "sea20": 100,
        "sea20cur": "usd",
        "sea40dc": 150,
        "sea40dccur": "usd",
        "sea40hc": 180,
        "sea40hccur": "usd",
    }

    route = create_route(containers, companies, points, {}, row, _fields_config(), RouteType.SEA)

    dc40 = [p for p in route.prices if p.container.type is ContainerType.DC and p.container.size == 40]
    assert len(dc40) == 1
    assert dc40[0].value == 150
    assert dc40[0].currency == "USD"
