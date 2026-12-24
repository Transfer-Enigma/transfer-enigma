import datetime
from types import SimpleNamespace
from unittest.mock import patch

import pytest
from data.fesco.api_client.containers import search_container_ids as fesco_search
from data.internal import aggregators
from data.internal.aggregators.containers import search_container_ids as internal_search
from entrypoints.user.schemas.form_requests import CalculateFormRequest
from pydantic import ValidationError
from services.routes.calculation import _get_routes, prefer_requested_container_prices
from shared.database import Database
from shared.models.container_designation import (
    normalize_container_suffix,
    parse_container_designation,
)
from shared.models.route_entities import ContainerItem, PriceItem, RouteResult, RouteSegment
from shared.orm.route import ContainerOwner, RouteType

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


def test_parse_container_designation():
    assert parse_container_designation("20HC") == (20, "HC")
    assert parse_container_designation("45RF") == (45, "RF")
    assert parse_container_designation(" 40dc ") == (40, "DC")
    assert parse_container_designation("20hc") == (20, "HC")


@pytest.mark.parametrize("value", ["20", "40", "", "DC", "DC20", "20-DC", "20DC1234567", 20, 40, None])
def test_parse_container_designation_rejects_invalid(value):
    with pytest.raises(ValueError):
        parse_container_designation(value)


def test_normalize_container_suffix():
    assert normalize_container_suffix(" rf ") == "RF"
    assert normalize_container_suffix("dc") == "DC"
    with pytest.raises(ValueError):
        normalize_container_suffix("TOOLONG7")
    with pytest.raises(ValueError):
        normalize_container_suffix("R F")


def test_request_normalizes_free_form_container_types():
    assert _request("20HC").containerType == "20HC"
    assert _request("45rf").containerType == "45RF"
    assert _request("40dc").containerType == "40DC"
    assert _request(" 20dc ").containerType == "20DC"


@pytest.mark.parametrize("value", ["20", "40", "XX", "20-DC", 20, 40])
def test_request_rejects_invalid_container_type(value):
    with pytest.raises(ValidationError):
        _request(value)


def _containers() -> list[SimpleNamespace]:
    return [
        SimpleNamespace(id=1, size=40, type="DC", weight_from=0, weight_to=28),
        SimpleNamespace(id=2, size=40, type="HC", weight_from=0, weight_to=28),
        SimpleNamespace(id=3, size=20, type="DC", weight_from=0, weight_to=24),
        SimpleNamespace(id=4, size=20, type="DC", weight_from=24, weight_to=28),
    ]


def test_internal_search_returns_both_pools_for_40dc():
    assert internal_search(_containers(), 20, "40DC") == [1, 2]
    dc_only = [c for c in _containers() if c.id != 2]
    assert internal_search(dc_only, 20, "40DC") == [1]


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
    assert fesco_search(containers, 20, "40DC") == ["dc", "hc"]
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


def test_prefer_requested_only_marks_40dc_hc_substitution():
    route = RouteResult(segments=[_segment_with_prices([_price("DC", 100.0)])])

    prefer_requested_container_prices([route], "40HC")

    segment = route.segments[0]
    assert [p.value for p in segment.prices] == [100.0]
    assert segment.container_substituted is False


def test_prefer_requested_deduplicates_fesco_dc_hc_pair():
    hc_route = RouteResult(segments=[_segment_with_prices([_price("HC", 90.0)])])
    dc_route = RouteResult(segments=[_segment_with_prices([_price("DC", 100.0)])])
    routes = [hc_route, dc_route]

    result = prefer_requested_container_prices(routes, "40DC")

    assert result == [dc_route]
    assert routes == [dc_route]
    assert [p.value for p in dc_route.segments[0].prices] == [100.0]
    assert dc_route.segments[0].container_substituted is False


@pytest.mark.asyncio
async def test_40dc_request_returns_hc_only_route_with_guard_and_drop(sqlite_db: Database):
    async with sqlite_db.session_context() as session:
        company = CompanyFactory(name="SubCo")
        point_a = PointFactory(city="AlphaSub", RU_city="АльфаСаб")
        point_mid = PointFactory(city="MidSub", RU_city="МидСаб")
        point_b = PointFactory(city="BetaSub", RU_city="БетаСаб")
        dc40 = ContainerFactory(
            size=40, type="DC", weight_from=0, weight_to=28, name="40DC≤28t"
        )
        hc40 = ContainerFactory(
            size=40, type="HC", weight_from=0, weight_to=28, name="40HC≤28t"
        )
        session.add_all([company, point_a, point_mid, point_b, dc40, hc40])
        await session.flush()

        sea_route = RouteFactory(
            company_id=company.id,
            start_point_id=point_a.id,
            end_point_id=point_mid.id,
            type=RouteType.SEA,
            container_owner=ContainerOwner.COC,
            is_through=False,
        )
        rail_route = RouteFactory(
            company_id=company.id,
            start_point_id=point_mid.id,
            end_point_id=point_b.id,
            type=RouteType.RAIL,
            container_owner=ContainerOwner.COC,
            is_through=False,
        )
        session.add_all([sea_route, rail_route])
        await session.flush()

        session.add_all([
            PriceFactory(route_id=sea_route.id, container_id=hc40.id, value=180.0),
            PriceFactory(route_id=rail_route.id, container_id=hc40.id, value=90.0),
        ])
        await session.flush()

        guard = ServiceFactory(name="guard40", internal_name="guard40")
        session.add(guard)
        await session.flush()
        session.add(ServicePriceFactory(
            route_id=sea_route.id, service_id=guard.id, container_id=hc40.id, price=10.0,
        ))
        session.add(DropFactory(
            company_id=company.id,
            container_id=hc40.id,
            start_point_id=point_mid.id,
            end_point_id=point_b.id,
            price=50.0,
        ))
        await session.commit()

    with (
        patch("data.internal.aggregators.containers.get_database", return_value=sqlite_db),
        patch("data.internal.aggregators.routes.get_database", return_value=sqlite_db),
    ):
        routes = list(await _get_routes(
            aggregators, datetime.date(2024, 6, 15), point_a.id, point_b.id, 20, "40DC",
        ))

    assert len(routes) == 1
    route = routes[0]
    assert len(route.segments) == 2
    assert all(segment.container_substituted for segment in route.segments)
    assert all(
        price.container is not None and price.container.type == "HC"
        for segment in route.segments
        for price in segment.prices
    )
    assert [service.name for service in route.services] == ["guard40"]
    assert route.drop is not None
    assert route.drop.price == 50.0
