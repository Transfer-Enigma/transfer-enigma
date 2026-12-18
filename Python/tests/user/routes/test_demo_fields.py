import pytest
from services.routes.calculation import _strip_demo_fields
from shared.models.route_entities import RouteSegment


class TestStripDemoFields:
    def test_removes_company_from_segments(self):
        seg1 = _make_segment(company="CompanyA")
        seg2 = _make_segment(company="CompanyB", id=2)
        routes = [([seg1, seg2], None, False, [])]
        _strip_demo_fields(routes, ["company"])
        assert seg1.company is None
        assert seg2.company is None

    def test_preserves_other_fields(self):
        seg = _make_segment(company="CompanyA")
        routes = [([seg], None, False, [])]
        _strip_demo_fields(routes, ["company"])
        assert seg.company is None
        assert seg.id == 1
        assert seg.type == "RAIL"

    def test_multiple_routes(self):
        seg1 = _make_segment(company="Co1")
        seg2 = _make_segment(company="Co2", id=2)
        routes = [
            ([seg1], None, False, []),
            ([seg2], None, False, []),
        ]
        _strip_demo_fields(routes, ["company"])
        assert seg1.company is None
        assert seg2.company is None


def _make_segment(company: str = "CompanyA", **kwargs) -> RouteSegment:
    return RouteSegment(
        id=kwargs.get("id", 1),
        company=company,
        type=kwargs.get("type", "RAIL"),
        effectiveFrom="2024-01-01",
        effectiveTo="2025-12-31",
        startPointCountry="RU",
        startPointName="Moscow",
        endPointCountry="CN",
        endPointName="Shanghai",
    )


@pytest.mark.asyncio
async def test_strip_demo_fields_no_routes():
    routes = []
    _strip_demo_fields(routes)
    assert routes == []


@pytest.mark.asyncio
async def test_strip_demo_fields_empty_segments_list():
    routes = [([], None, False, [])]
    _strip_demo_fields(routes)
    assert routes[0][0] == []
