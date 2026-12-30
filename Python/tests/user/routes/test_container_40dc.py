import datetime
from types import SimpleNamespace
from typing import Any
from unittest.mock import patch

import pandas as pd
import pytest
from data.fesco.api_client.containers import search_container_ids as fesco_search
from data.internal import aggregators
from data.internal.aggregators.containers import search_container_ids as internal_search
from entrypoints.user.schemas.form_requests import CalculateFormRequest
from pydantic import ValidationError
from services.routes.calculation import _get_routes, prefer_requested_container_prices
from services.routes_loading.detail.uploader import create_route
from services.routes_loading.processor import process_routes_df
from shared.database import Database
from shared.exceptions.routes_loading import LoadingErrorException
from shared.models.container_designation import (
    normalize_container_suffix,
    parse_container_designation,
)
from shared.models.route_entities import (
    ContainerItem,
    DropItem,
    PriceItem,
    RouteResult,
    RouteSegment,
    ServiceItem,
)
from shared.models.upoader_fields_config import DEFAULT_UPLOADER_FIELDS_CONFIG, UploaderFieldsConfig
from shared.orm.container import ContainerModel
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


@pytest.mark.parametrize("size", [20, 45])
def test_search_returns_both_pools_for_dc_of_any_size(size):
    internal_containers = [
        SimpleNamespace(id=1, size=size, type="DC", weight_from=0, weight_to=28),
        SimpleNamespace(id=2, size=size, type="HC", weight_from=0, weight_to=28),
    ]
    assert internal_search(internal_containers, 20, f"{size}DC") == [1, 2]
    assert internal_search(internal_containers[1:], 20, f"{size}DC") == [2]

    fesco_containers = [
        ContainerItem(id="dc", size=size, type="DC", weight_from=0, weight_to=28, name=f"{size}DC"),
        ContainerItem(id="hc", size=size, type="HC", weight_from=0, weight_to=28, name=f"{size}HC"),
    ]
    assert fesco_search(fesco_containers, 20, f"{size}DC") == ["dc", "hc"]
    assert fesco_search(fesco_containers[1:], 20, f"{size}DC") == ["hc"]


def test_search_returns_all_same_size_types():
    internal_containers = [
        SimpleNamespace(id=1, size=40, type="DC", weight_from=0, weight_to=28),
        SimpleNamespace(id=2, size=40, type="HC", weight_from=0, weight_to=28),
        SimpleNamespace(id=3, size=40, type="RF", weight_from=0, weight_to=28),
    ]
    assert internal_search(internal_containers, 20, "40HC") == [1, 2, 3]
    assert internal_search(internal_containers, 20, "40RF") == [1, 2, 3]
    assert internal_search(internal_containers, 20, "20HC") == []

    fesco_containers = [
        ContainerItem(id="dc", size=40, type="DC", weight_from=0, weight_to=28, name="40DC"),
        ContainerItem(id="hc", size=40, type="HC", weight_from=0, weight_to=28, name="40HC"),
        ContainerItem(id="rf", size=40, type="RF", weight_from=0, weight_to=28, name="40RF"),
    ]
    assert fesco_search(fesco_containers, 20, "40HC") == ["dc", "hc", "rf"]
    assert fesco_search(fesco_containers, 20, "40RF") == ["dc", "hc", "rf"]


def test_internal_search_applies_weight_bucket_inside_each_type_group():
    containers = [
        SimpleNamespace(id=1, size=40, type="DC", weight_from=0, weight_to=24),
        SimpleNamespace(id=2, size=40, type="DC", weight_from=24, weight_to=28),
        SimpleNamespace(id=3, size=40, type="HC", weight_from=24, weight_to=28),
        SimpleNamespace(id=4, size=40, type="RF", weight_from=0, weight_to=24),
    ]

    assert internal_search(containers, 24, "40RF") == [1, 3, 4]


def test_fesco_search_prefers_exact_and_falls_back():
    containers = [
        ContainerItem(id="dc", size=40, type="DC", weight_from=0, weight_to=28, name="40DC"),
        ContainerItem(id="hc", size=40, type="HC", weight_from=0, weight_to=28, name="40HC"),
    ]
    assert fesco_search(containers, 20, "40DC") == ["dc", "hc"]
    assert fesco_search(containers[1:], 20, "40DC") == ["hc"]
    assert fesco_search(containers, 20, "40RF") == ["dc", "hc"]


def _segment_with_prices(prices: list[PriceItem], segment_id: int = 1) -> RouteSegment:
    return RouteSegment(
        id=segment_id,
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


def _price(container_type: str, value: float, size: int = 40) -> PriceItem:
    return PriceItem(
        container=ContainerItem(id=1, type=container_type, size=size, name=f"{size}{container_type}"),
        value=value,
        currency="USD",
    )


def _service_item(name: str, container_type: str | None, size: int = 40) -> ServiceItem:
    container = None
    if container_type is not None:
        container = ContainerItem(id=1, type=container_type, size=size, name=f"{size}{container_type}")
    return ServiceItem(segment_id=1, name=name, description="", container=container)


def _drop_item(container_type: str | None, size: int = 40) -> DropItem:
    container = None
    if container_type is not None:
        container = ContainerItem(id=1, type=container_type, size=size, name=f"{size}{container_type}")
    return DropItem(price=50.0, conversation_percents=0.0, currency="USD", container=container)


def _route_with_segment_prices(
    prices_by_segment: list[list[PriceItem]],
    first_segment_id: int = 1,
) -> RouteResult:
    return RouteResult(
        segments=[
            _segment_with_prices(prices, segment_id=first_segment_id + index)
            for index, prices in enumerate(prices_by_segment)
        ]
    )


def test_prefer_requested_keeps_exact_dc_price():
    route = RouteResult(segments=[_segment_with_prices([_price("DC", 100.0), _price("HC", 90.0)])])

    result = prefer_requested_container_prices([route], "40DC")

    assert len(result) == 1
    segment = result[0].segments[0]
    assert [p.value for p in segment.prices] == [100.0]
    assert segment.container_substituted is False


def test_prefer_requested_marks_hc_substitution():
    route = RouteResult(segments=[_segment_with_prices([_price("HC", 90.0)])])

    result = prefer_requested_container_prices([route], "40DC")

    assert len(result) == 1
    segment = result[0].segments[0]
    assert [p.value for p in segment.prices] == [90.0]
    assert segment.container_substituted is True
    assert route.segments[0].container_substituted is False


def test_prefer_exact_dc_filters_hc_service_and_drop():
    route = RouteResult(
        segments=[_segment_with_prices([_price("DC", 100.0), _price("HC", 90.0)])],
        services=[
            _service_item("guard-hc", "HC"),
            _service_item("general", None),
            _service_item("doc-dc", "DC"),
            _service_item("doc-20dc", "DC", size=20),
        ],
        drop=_drop_item("HC"),
    )

    result = prefer_requested_container_prices([route], "40DC")

    assert len(result) == 1
    assert [service.name for service in result[0].services] == ["general", "doc-dc"]
    assert result[0].drop is None


def test_prefer_alt_hc_copy_keeps_hc_service_and_drop_filters_dc():
    route = _route_with_segment_prices([
        [_price("DC", 100.0), _price("HC", 90.0)],
        [_price("HC", 110.0)],
    ])
    route.services = [
        _service_item("doc-dc", "DC"),
        _service_item("guard-hc", "hc"),
        _service_item("general", None),
    ]
    route.drop = _drop_item("HC")

    result = prefer_requested_container_prices([route], "40DC")

    assert len(result) == 1
    assert result[0] is not route
    assert [service.name for service in result[0].services] == ["guard-hc", "general"]
    assert result[0].drop is not None
    assert result[0].drop.price == 50.0
    assert [service.name for service in route.services] == ["doc-dc", "guard-hc", "general"]
    assert route.drop is not None


def test_prefer_exact_dc_prefers_copy_with_dc_drop_over_earlier_hc_drop():
    hc_drop_route = RouteResult(
        segments=[_segment_with_prices([_price("DC", 100.0)])],
        drop=DropItem(price=50.0, conversation_percents=0.0, currency="USD", container=_drop_item("HC").container),
        drop_off_required=True,
    )
    dc_drop_route = RouteResult(
        segments=[_segment_with_prices([_price("DC", 100.0)])],
        drop=DropItem(price=60.0, conversation_percents=0.0, currency="USD", container=_drop_item("DC").container),
        drop_off_required=True,
    )

    result = prefer_requested_container_prices([hc_drop_route, dc_drop_route], "40DC")

    assert result == [dc_drop_route]
    assert result[0].drop is not None
    assert result[0].drop.price == 60.0
    assert result[0].drop.container is not None
    assert result[0].drop.container.type == "DC"


def test_prefer_exact_dc_prefers_copy_with_dc_drop_over_later_hc_drop():
    dc_drop_route = RouteResult(
        segments=[_segment_with_prices([_price("DC", 100.0)])],
        drop=DropItem(price=60.0, conversation_percents=0.0, currency="USD", container=_drop_item("DC").container),
        drop_off_required=True,
    )
    hc_drop_route = RouteResult(
        segments=[_segment_with_prices([_price("DC", 100.0)])],
        drop=DropItem(price=50.0, conversation_percents=0.0, currency="USD", container=_drop_item("HC").container),
        drop_off_required=True,
    )

    result = prefer_requested_container_prices([dc_drop_route, hc_drop_route], "40DC")

    assert result == [dc_drop_route]
    assert result[0].drop is not None
    assert result[0].drop.price == 60.0


def test_prefer_alt_hc_copies_prefer_copy_with_hc_drop():
    dc_drop_route = RouteResult(
        segments=[_segment_with_prices([_price("HC", 90.0)])],
        drop=_drop_item("DC"),
    )
    hc_drop_route = RouteResult(
        segments=[_segment_with_prices([_price("HC", 90.0)])],
        drop=DropItem(price=70.0, conversation_percents=0.0, currency="USD", container=_drop_item("HC").container),
    )

    result = prefer_requested_container_prices([dc_drop_route, hc_drop_route], "40DC")

    assert len(result) == 1
    assert result[0].drop is not None
    assert result[0].drop.price == 70.0
    assert result[0].drop.container is not None
    assert result[0].drop.container.type == "HC"


def test_prefer_direct_route_without_drop_off_is_kept():
    route = RouteResult(segments=[_segment_with_prices([_price("DC", 100.0)])])

    result = prefer_requested_container_prices([route], "40DC")

    assert result == [route]
    assert route.drop is None
    assert route.drop_off_required is False


def test_prefer_required_drop_of_other_type_excludes_exact_dc_route():
    route = RouteResult(
        segments=[_segment_with_prices([_price("DC", 100.0)])],
        drop=_drop_item("HC"),
        drop_off_required=True,
    )

    result = prefer_requested_container_prices([route], "40DC")

    assert result == []


def test_prefer_alt_hc_copy_with_required_hc_drop_is_kept():
    route = _route_with_segment_prices([
        [_price("DC", 100.0), _price("HC", 90.0)],
        [_price("HC", 110.0)],
    ])
    route.drop = _drop_item("HC")
    route.drop_off_required = True

    result = prefer_requested_container_prices([route], "40DC")

    assert len(result) == 1
    assert result[0].drop is not None


def test_prefer_alt_hc_copy_with_only_dc_drop_and_required_drop_is_excluded():
    route = _route_with_segment_prices([
        [_price("DC", 100.0), _price("HC", 90.0)],
        [_price("HC", 110.0)],
    ])
    route.drop = _drop_item("DC")
    route.drop_off_required = True

    result = prefer_requested_container_prices([route], "40DC")

    assert result == []


def test_prefer_requested_no_substitution_label_without_same_size_alternative():
    route = RouteResult(segments=[_segment_with_prices([_price("DC", 100.0, size=20)])])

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


def test_prefer_requested_deduplicates_fesco_duplicates_per_alternative():
    hc_route = RouteResult(segments=[_segment_with_prices([_price("HC", 90.0)])])
    hc_duplicate = RouteResult(segments=[_segment_with_prices([_price("HC", 95.0)])])
    dc_route = RouteResult(segments=[_segment_with_prices([_price("DC", 80.0)])])
    routes = [hc_route, hc_duplicate, dc_route]

    result = prefer_requested_container_prices(routes, "40RF")

    assert len(result) == 2
    assert [p.value for p in result[0].segments[0].prices] == [90.0]
    assert result[0].segments[0].prices[0].container.type == "HC"
    assert result[0].segments[0].container_substituted is True
    assert [p.value for p in result[1].segments[0].prices] == [80.0]
    assert result[1].segments[0].prices[0].container.type == "DC"
    assert result[1].segments[0].container_substituted is True
    assert routes == result


def test_prefer_requested_keeps_empty_segment_as_before():
    route = RouteResult(segments=[_segment_with_prices([])])

    result = prefer_requested_container_prices([route], "40DC")

    assert result == [route]
    assert route.segments[0].prices == []
    assert route.segments[0].container_substituted is False


def test_prefer_requested_suppresses_passthrough_copy_when_alternative_copy_exists():
    passthrough = RouteResult(segments=[_segment_with_prices([_price("DC", 100.0, size=20)])])
    alternative = RouteResult(segments=[_segment_with_prices([_price("HC", 90.0)])])

    result = prefer_requested_container_prices([passthrough, alternative], "40DC")

    assert len(result) == 1
    assert [p.value for p in result[0].segments[0].prices] == [90.0]
    assert result[0].segments[0].prices[0].container.type == "HC"
    assert result[0].segments[0].container_substituted is True


def test_prefer_requested_keeps_route_without_segments():
    route = RouteResult(segments=[])

    result = prefer_requested_container_prices([route], "40DC")

    assert result == [route]


def test_prefer_requested_keeps_segment_without_exact_or_fallback_as_before():
    route = RouteResult(segments=[_segment_with_prices([_price("DC", 100.0, size=20)])])

    result = prefer_requested_container_prices([route], "40DC")

    assert result == [route]
    assert [p.value for p in route.segments[0].prices] == [100.0]
    assert route.segments[0].container_substituted is False


def test_prefer_requested_keeps_all_exact_multi_segment_route():
    route = _route_with_segment_prices([
        [_price("DC", 100.0)],
        [_price("DC", 120.0)],
    ])

    result = prefer_requested_container_prices([route], "40DC")

    assert result == [route]
    assert [[p.value for p in segment.prices] for segment in route.segments] == [[100.0], [120.0]]
    assert [segment.container_substituted for segment in route.segments] == [False, False]


def test_prefer_requested_exact_wins_on_every_segment_with_both_prices():
    route = _route_with_segment_prices([
        [_price("DC", 100.0), _price("HC", 90.0)],
        [_price("DC", 120.0), _price("HC", 110.0)],
    ])

    result = prefer_requested_container_prices([route], "40DC")

    assert len(result) == 1
    assert [[p.value for p in segment.prices] for segment in result[0].segments] == [[100.0], [120.0]]
    assert [segment.container_substituted for segment in result[0].segments] == [False, False]


def test_prefer_requested_uses_hc_on_all_segments_when_fallback_covers_whole_route():
    route = _route_with_segment_prices([
        [_price("DC", 100.0), _price("HC", 90.0)],
        [_price("HC", 110.0)],
        [_price("DC", 200.0), _price("HC", 190.0)],
    ])

    result = prefer_requested_container_prices([route], "40DC")

    assert len(result) == 1
    assert result[0] is not route
    assert [[p.value for p in segment.prices] for segment in result[0].segments] == [[90.0], [110.0], [190.0]]
    assert [segment.container_substituted for segment in result[0].segments] == [True, True, True]
    assert [[p.value for p in segment.prices] for segment in route.segments] == [[100.0, 90.0], [110.0], [200.0, 190.0]]


def test_prefer_requested_drops_route_with_fallback_only_and_exact_only_segments():
    route = _route_with_segment_prices([
        [_price("HC", 90.0)],
        [_price("DC", 120.0)],
    ])
    routes = [route]

    result = prefer_requested_container_prices(routes, "40DC")

    assert result == []
    assert routes == []


def test_prefer_requested_keeps_alternative_route_with_empty_segment():
    drop = _drop_item("HC")
    route = _route_with_segment_prices([
        [_price("HC", 90.0)],
        [],
    ])
    route.drop = drop
    route.drop_options = [drop]
    route.drop_off_required = True
    routes = [route]

    result = prefer_requested_container_prices(routes, "40DC")

    assert len(result) == 1
    assert [[p.value for p in segment.prices] for segment in result[0].segments] == [[90.0], []]
    assert [segment.container_substituted for segment in result[0].segments] == [True, True]
    assert result[0].drop is not None
    assert routes == result


def test_prefer_requested_other_size_only_segment_is_neutral_for_alternative():
    route = _route_with_segment_prices([
        [_price("HC", 90.0)],
        [_price("DC", 120.0, size=20)],
    ])

    result = prefer_requested_container_prices([route], "40DC")

    assert len(result) == 1
    assert [[p.value for p in segment.prices] for segment in result[0].segments] == [[90.0], []]
    assert [segment.container_substituted for segment in result[0].segments] == [True, True]


def test_prefer_exact_route_without_matching_drop_falls_back_to_viable_alternative():
    hc_drop = _drop_item("HC")
    route = _route_with_segment_prices([
        [_price("DC", 100.0), _price("HC", 90.0)],
        [_price("DC", 120.0), _price("HC", 110.0)],
    ])
    route.drop = hc_drop
    route.drop_options = [hc_drop]
    route.drop_off_required = True

    result = prefer_requested_container_prices([route], "40DC")

    assert len(result) == 1
    assert result[0].segments[0].container_substituted is True
    assert [[p.value for p in segment.prices] for segment in result[0].segments] == [[90.0], [110.0]]
    assert result[0].drop is not None
    assert result[0].drop.price == 50.0
    assert result[0].drop.container is not None
    assert result[0].drop.container.type == "HC"


@pytest.mark.parametrize(
    ("container_type", "size", "exact_type", "alternative_type"),
    [
        ("20DC", 20, "DC", "HC"),
        ("45DC", 45, "DC", "HC"),
        ("20HC", 20, "HC", "DC"),
        ("40HC", 40, "HC", "DC"),
    ],
)
def test_prefer_requested_emits_one_copy_for_the_only_covering_alternative(
    container_type, size, exact_type, alternative_type
):
    route = _route_with_segment_prices([
        [_price(exact_type, 100.0, size=size), _price(alternative_type, 90.0, size=size)],
        [_price(alternative_type, 110.0, size=size)],
        [_price(exact_type, 200.0, size=size), _price(alternative_type, 190.0, size=size)],
    ])

    result = prefer_requested_container_prices([route], container_type)

    assert len(result) == 1
    assert result[0] is not route
    assert [[p.value for p in segment.prices] for segment in result[0].segments] == [[90.0], [110.0], [190.0]]
    assert [segment.container_substituted for segment in result[0].segments] == [True, True, True]
    assert all(
        price.container is not None
        and price.container.size == size
        and price.container.type == alternative_type
        for segment in result[0].segments
        for price in segment.prices
    )


@pytest.mark.parametrize(
    ("container_type", "size", "exact_type", "alternative_type"),
    [
        ("20DC", 20, "DC", "HC"),
        ("45DC", 45, "DC", "HC"),
        ("20HC", 20, "HC", "DC"),
    ],
)
def test_prefer_requested_drops_route_with_alternative_only_and_exact_only_segments(
    container_type, size, exact_type, alternative_type
):
    route = _route_with_segment_prices([
        [_price(alternative_type, 90.0, size=size)],
        [_price(exact_type, 120.0, size=size)],
    ])
    routes = [route]

    result = prefer_requested_container_prices(routes, container_type)

    assert result == []
    assert routes == []


def test_prefer_requested_rf_emits_copy_per_covering_alternative():
    route = _route_with_segment_prices([
        [_price("RF", 1000.0), _price("HC", 90.0), _price("DC", 80.0)],
        [_price("HC", 120.0), _price("DC", 110.0)],
    ])

    result = prefer_requested_container_prices([route], "40RF")

    assert len(result) == 2
    assert [[p.value for p in segment.prices] for segment in result[0].segments] == [[80.0], [110.0]]
    assert [segment.container_substituted for segment in result[0].segments] == [True, True]
    assert all(
        price.container is not None and price.container.type == "DC"
        for segment in result[0].segments
        for price in segment.prices
    )
    assert [[p.value for p in segment.prices] for segment in result[1].segments] == [[90.0], [120.0]]
    assert [segment.container_substituted for segment in result[1].segments] == [True, True]
    assert all(
        price.container is not None and price.container.type == "HC"
        for segment in result[1].segments
        for price in segment.prices
    )


def test_prefer_requested_dc_emits_copy_per_covering_alternative():
    route = _route_with_segment_prices([
        [_price("DC", 1000.0), _price("HC", 90.0), _price("RF", 95.0)],
        [_price("HC", 120.0), _price("RF", 125.0)],
    ])

    result = prefer_requested_container_prices([route], "40DC")

    assert len(result) == 2
    assert [[p.value for p in segment.prices] for segment in result[0].segments] == [[90.0], [120.0]]
    assert all(
        price.container is not None and price.container.type == "HC"
        for segment in result[0].segments
        for price in segment.prices
    )
    assert [[p.value for p in segment.prices] for segment in result[1].segments] == [[95.0], [125.0]]
    assert all(
        price.container is not None and price.container.type == "RF"
        for segment in result[1].segments
        for price in segment.prices
    )
    assert all(segment.container_substituted for copy in result for segment in copy.segments)


def test_prefer_requested_drops_route_when_alternative_types_differ_per_segment():
    route = _route_with_segment_prices([
        [_price("HC", 90.0)],
        [_price("DC", 110.0)],
    ])
    routes = [route]

    result = prefer_requested_container_prices(routes, "40RF")

    assert result == []
    assert routes == []


@pytest.mark.parametrize(
    ("container_type", "exact_price", "other_price"),
    [
        ("20DC", _price("DC", 100.0, size=20), _price("HC", 90.0, size=20)),
        ("40HC", _price("HC", 100.0), _price("DC", 90.0)),
        ("20HC", _price("HC", 100.0, size=20), _price("DC", 90.0, size=20)),
    ],
)
def test_prefer_requested_keeps_only_exact_on_every_segment(container_type, exact_price, other_price):
    route = _route_with_segment_prices([
        [exact_price, other_price],
        [exact_price],
    ])

    result = prefer_requested_container_prices([route], container_type)

    assert result == [route]
    assert [[p.value for p in segment.prices] for segment in route.segments] == [[100.0], [100.0]]
    assert [segment.container_substituted for segment in route.segments] == [False, False]


def test_prefer_requested_prefers_priced_hc_over_empty_on_exact_tie():
    empty_route = RouteResult(segments=[_segment_with_prices([])])
    hc_route = RouteResult(segments=[_segment_with_prices([_price("HC", 90.0)])])
    routes = [empty_route, hc_route]

    result = prefer_requested_container_prices(routes, "40DC")

    assert len(result) == 1
    assert routes == result
    assert [p.value for p in result[0].segments[0].prices] == [90.0]
    assert result[0].segments[0].container_substituted is True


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


def _container(size: int, type_: str, name: str) -> ContainerModel:
    container = ContainerFactory(size=size, type=type_, name=name)
    container.id = hash(name) % 10000
    return container


def test_create_route_loads_40dc_price():
    containers = {
        (20, "DC", 0, 24): _container(20, "DC", "20DC≤24t"),
        (20, "DC", 24, 28): _container(20, "DC", "20DC 24-28t"),
        (40, "DC", 0, 28): _container(40, "DC", "40DC≤28t"),
        (40, "HC", 0, 28): _container(40, "HC", "40HC≤28t"),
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

    dc40 = [p for p in route.prices if p.container.type == "DC" and p.container.size == 40]
    assert len(dc40) == 1
    assert dc40[0].value == 150
    assert dc40[0].currency == "USD"


def test_create_route_missing_40dc_container_raises_loading_error():
    containers = {
        (20, "DC", 0, 24): _container(20, "DC", "20DC≤24t"),
        (20, "DC", 24, 28): _container(20, "DC", "20DC 24-28t"),
        (40, "HC", 0, 28): _container(40, "HC", "40HC≤28t"),
    }
    companies = {"CO": CompanyFactory(name="CO")}
    points = {
        "alpha": PointFactory(city="Alpha"),
        "beta": PointFactory(city="Beta"),
    }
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

    with pytest.raises(LoadingErrorException):
        create_route(containers, companies, points, {}, row, _fields_config(), RouteType.SEA)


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


@pytest.mark.asyncio
async def test_40dc_exact_dc_request_excludes_route_when_only_hc_drop_exists(sqlite_db: Database):
    async with sqlite_db.session_context() as session:
        company = CompanyFactory(name="ExactDcCo")
        point_a = PointFactory(city="AlphaExact", RU_city="АльфаТочн")
        point_mid = PointFactory(city="MidExact", RU_city="МидТочн")
        point_b = PointFactory(city="BetaExact", RU_city="БетаТочн")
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
            PriceFactory(route_id=sea_route.id, container_id=dc40.id, value=180.0),
            PriceFactory(route_id=rail_route.id, container_id=dc40.id, value=90.0),
        ])
        await session.flush()

        guard = ServiceFactory(name="guardExact", internal_name="guardExact")
        general = ServiceFactory(name="generalExact", internal_name="generalExact")
        session.add_all([guard, general])
        await session.flush()
        session.add(ServicePriceFactory(
            route_id=sea_route.id, service_id=guard.id, container_id=hc40.id, price=10.0,
        ))
        session.add(ServicePriceFactory(
            route_id=sea_route.id, service_id=general.id, container_id=None, price=5.0,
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

    assert routes == []


@pytest.mark.asyncio
async def test_40dc_embedded_drop_off_route_is_returned_without_drop_row(sqlite_db: Database):
    async with sqlite_db.session_context() as session:
        company = CompanyFactory(name="EmbeddedCo")
        point_a = PointFactory(city="AlphaEmbedded", RU_city="АльфаВстр")
        point_mid = PointFactory(city="MidEmbedded", RU_city="МидВстр")
        point_b = PointFactory(city="BetaEmbedded", RU_city="БетаВстр")
        dc40 = ContainerFactory(
            size=40, type="DC", weight_from=0, weight_to=28, name="40DC≤28t"
        )
        session.add_all([company, point_a, point_mid, point_b, dc40])
        await session.flush()

        sea_route = RouteFactory(
            company_id=company.id,
            start_point_id=point_a.id,
            end_point_id=point_mid.id,
            dropp_off_point_id=point_b.id,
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
            PriceFactory(route_id=sea_route.id, container_id=dc40.id, value=180.0),
            PriceFactory(route_id=rail_route.id, container_id=dc40.id, value=90.0),
        ])
        await session.commit()

    with (
        patch("data.internal.aggregators.containers.get_database", return_value=sqlite_db),
        patch("data.internal.aggregators.routes.get_database", return_value=sqlite_db),
    ):
        routes = list(await _get_routes(
            aggregators, datetime.date(2024, 6, 15), point_a.id, point_b.id, 20, "40DC",
        ))

    assert len(routes) == 1
    assert routes[0].drop is None
    assert routes[0].drop_off_required is False


@pytest.mark.asyncio
async def test_40dc_exact_dc_request_keeps_dc_drop_when_hc_drop_also_exists(sqlite_db: Database):
    async with sqlite_db.session_context() as session:
        company = CompanyFactory(name="TwoDropsCo")
        point_a = PointFactory(city="AlphaTwoDrops", RU_city="АльфаДва")
        point_mid = PointFactory(city="MidTwoDrops", RU_city="МидДва")
        point_b = PointFactory(city="BetaTwoDrops", RU_city="БетаДва")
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
            PriceFactory(route_id=sea_route.id, container_id=dc40.id, value=180.0),
            PriceFactory(route_id=rail_route.id, container_id=dc40.id, value=90.0),
            DropFactory(
                company_id=company.id,
                container_id=hc40.id,
                start_point_id=point_mid.id,
                end_point_id=point_b.id,
                price=50.0,
            ),
            DropFactory(
                company_id=company.id,
                container_id=dc40.id,
                start_point_id=point_mid.id,
                end_point_id=point_b.id,
                price=60.0,
            ),
        ])
        await session.commit()

    with (
        patch("data.internal.aggregators.containers.get_database", return_value=sqlite_db),
        patch("data.internal.aggregators.routes.get_database", return_value=sqlite_db),
    ):
        routes = list(await _get_routes(
            aggregators, datetime.date(2024, 6, 15), point_a.id, point_b.id, 20, "40DC",
        ))

    assert len(routes) == 1
    assert routes[0].drop is not None
    assert routes[0].drop.price == 60.0


@pytest.mark.asyncio
async def test_40dc_request_drops_mixed_dc_hc_route(sqlite_db: Database):
    async with sqlite_db.session_context() as session:
        company = CompanyFactory(name="MixedCo")
        point_a = PointFactory(city="AlphaMixed", RU_city="АльфаМикс")
        point_mid = PointFactory(city="MidMixed", RU_city="МидМикс")
        point_b = PointFactory(city="BetaMixed", RU_city="БетаМикс")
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
            PriceFactory(route_id=rail_route.id, container_id=dc40.id, value=90.0),
        ])
        await session.commit()

    with (
        patch("data.internal.aggregators.containers.get_database", return_value=sqlite_db),
        patch("data.internal.aggregators.routes.get_database", return_value=sqlite_db),
    ):
        routes = list(await _get_routes(
            aggregators, datetime.date(2024, 6, 15), point_a.id, point_b.id, 20, "40DC",
        ))

    assert routes == []


def _fc_with_40dc() -> UploaderFieldsConfig:
    return UploaderFieldsConfig.model_validate({
        **DEFAULT_UPLOADER_FIELDS_CONFIG,
        "sea_40dc": "SEA40DC",
        "sea_40dc_currency": "SEA40DCCUR",
        "rail_40dc": "RAIL40DC",
        "rail_40dc_currency": "RAIL40DCCUR",
        "truck_40dc": "TRUCK40DC",
        "truck_40dc_currency": "TRUCK40DCCUR",
    })


def _route_df(fc: UploaderFieldsConfig, route_type: RouteType, extra: dict) -> pd.DataFrame:
    base: dict[str, Any] = {
        fc.start_point: ["Alpha"],
        fc.end_point: ["Beta"],
        fc.company: ["CO"],
        fc.effective_from: ["2030-01-01"],
        fc.effective_to: ["2030-12-31"],
    }
    if route_type is RouteType.SEA:
        base.update({fc.sea_20dc: [1000.0], fc.sea_40hc: [2000.0]})
    elif route_type is RouteType.RAIL:
        base.update({
            fc.rail_20dc24t: [1000.0],
            fc.rail_20dc28t: [1100.0],
            fc.rail_40hc: [2000.0],
        })
    else:
        base.update({fc.truck_20dc: [1000.0], fc.truck_40hc: [2000.0]})
    base.update(extra)
    return pd.DataFrame(base)


def test_process_routes_df_without_40dc_columns_defaults_sea_currency_to_usd():
    fc = _fc_with_40dc()
    warnings: list = []

    out = process_routes_df(_route_df(fc, RouteType.SEA, {}), RouteType.SEA, warnings, fc)

    assert not any(
        warning[0] == "InvalidCellValues"
        and any(column in (fc.sea_40dc, fc.sea_40dc_currency) for _row, column in warning[1])
        for warning in warnings
    )
    assert out[fc.sea_20dc_currency].iloc[0] == "USD"
    assert out[fc.sea_40dc_currency].iloc[0] == "USD"
    assert out[fc.sea_40hc_currency].iloc[0] == "USD"


def test_process_routes_df_without_40dc_columns_defaults_rail_currency_to_rub():
    fc = _fc_with_40dc()
    warnings: list = []

    out = process_routes_df(_route_df(fc, RouteType.RAIL, {}), RouteType.RAIL, warnings, fc)

    assert out[fc.rail_40dc_currency].iloc[0] == "РУБ"


def test_process_routes_df_warns_on_invalid_40dc_cells():
    fc = _fc_with_40dc()
    warnings: list = []

    process_routes_df(
        _route_df(fc, RouteType.SEA, {fc.sea_40dc: ["abc"], fc.sea_40dc_currency: ["123"]}),
        RouteType.SEA,
        warnings,
        fc,
    )

    assert ("InvalidCellValues", ((0, fc.sea_40dc),), "SEA") in warnings
    assert ("InvalidCellValues", ((0, fc.sea_40dc_currency),), "SEA") in warnings


@pytest.mark.parametrize(
    ("route_type", "price_attr", "currency_attr"),
    [
        (RouteType.RAIL, "rail_40dc", "rail_40dc_currency"),
        (RouteType.TRUCK, "truck_40dc", "truck_40dc_currency"),
    ],
)
def test_process_routes_df_warns_on_invalid_40dc_cells_other_legs(route_type, price_attr, currency_attr):
    fc = _fc_with_40dc()
    price_col = getattr(fc, price_attr)
    currency_col = getattr(fc, currency_attr)
    warnings: list = []

    process_routes_df(
        _route_df(fc, route_type, {price_col: ["abc"], currency_col: ["123"]}),
        route_type,
        warnings,
        fc,
    )

    assert ("InvalidCellValues", ((0, price_col),), route_type.value) in warnings
    assert ("InvalidCellValues", ((0, currency_col),), route_type.value) in warnings


def test_process_routes_df_accepts_valid_40dc_cells():
    fc = _fc_with_40dc()
    warnings: list = []

    out = process_routes_df(
        _route_df(fc, RouteType.RAIL, {fc.rail_40dc: [1500.0], fc.rail_40dc_currency: ["usd"]}),
        RouteType.RAIL,
        warnings,
        fc,
    )

    assert float(out[fc.rail_40dc].iloc[0]) == 1500.0
    assert not any(
        warning[0] == "InvalidCellValues"
        and any(column in (fc.rail_40dc, fc.rail_40dc_currency) for _row, column in warning[1])
        for warning in warnings
    )
