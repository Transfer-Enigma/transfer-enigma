import datetime
from unittest.mock import patch

from fastapi import HTTPException

import pytest
from entrypoints.admin.schemas.data_browser import CargoSanctionCreate
from entrypoints.user.schemas.form_requests import CalculateFormRequest
from pydantic import ValidationError
from services.crud.cargo import crud_cargo_sanctions
from services.routes.cargo import CargoCheck, apply_guard_to_routes, compute_cargo_check
from shared.database import Database
from shared.models.route_entities import RouteResult, RouteSegment, ServiceItem
from shared.orm.cargo import CargoCodeMappingModel, CargoGuardModel, CargoSanctionModel

from ...factories import ServiceFactory


async def _seed(session):
    session.add_all([
        CargoSanctionModel(code="850", sanctioned=False),
        CargoSanctionModel(code="8504", sanctioned=True),
        CargoSanctionModel(code="8507", sanctioned=False),
        CargoSanctionModel(code="27", sanctioned=True, price_threshold=1000.0, threshold_currency="USD"),
        CargoGuardModel(code="8504", guard_required=True),
        CargoGuardModel(code="8507", guard_required=False),
        CargoCodeMappingModel(code="85", name="Electrical machinery"),
    ])
    await session.commit()


@pytest.mark.asyncio
async def test_by_code_statuses_use_longest_prefix(sqlite_db: Database):
    async with sqlite_db.session_context() as session:
        await _seed(session)

    with patch("services.routes.cargo.get_database", return_value=sqlite_db):
        sanctioned = await compute_cargo_check(["850420"], "by_code")
        cleared = await compute_cargo_check(["850720"], "by_code")
        unknown = await compute_cargo_check(["9999"], "by_code")
        mixed_guards = await compute_cargo_check(["850420", "850720"], "by_code")

    assert sanctioned.sanctions_status == "sanctioned"
    assert sanctioned.guard_status == "required"
    assert sanctioned.codes[0].name == "Electrical machinery"

    assert cleared.sanctions_status == "not_sanctioned"
    assert cleared.guard_status == "not_required"

    assert unknown.sanctions_status == "needs_verification"
    assert unknown.guard_status == "needs_clarification"

    assert mixed_guards.guard_status == "needs_clarification"
    assert mixed_guards.sanctions_status == "sanctioned"


@pytest.mark.asyncio
async def test_threshold_rule_assumes_below_threshold(sqlite_db: Database):
    async with sqlite_db.session_context() as session:
        await _seed(session)

    with patch("services.routes.cargo.get_database", return_value=sqlite_db):
        check = await compute_cargo_check(["2701"], "by_code")

    assert check.sanctions_status == "needs_verification"
    assert check.assumption_value == 1000.0
    assert check.assumption_currency == "USD"


@pytest.mark.asyncio
async def test_manual_sanctions_modes(sqlite_db: Database):
    with patch("services.routes.cargo.get_database", return_value=sqlite_db):
        manual = await compute_cargo_check([], "sanctioned")
        unchecked = await compute_cargo_check([], "all")

    assert manual.sanctions_status == "sanctioned"
    assert manual.sanctions_manual is True
    assert manual.guard_status == "needs_clarification"
    assert unchecked.sanctions_status == "not_checked"
    assert unchecked.sanctions_manual is False


def _route_with_guard(segment_type: str, guard_service_id: int) -> RouteResult:
    segment = RouteSegment(
        id=1,
        company="Co",
        type=segment_type,
        effectiveFrom=datetime.date(2024, 1, 1),
        effectiveTo=datetime.date(2024, 12, 31),
        startPointCountry="CN",
        startPointName="Alpha",
        endPointCountry="RU",
        endPointName="Beta",
    )
    service = ServiceItem(
        segment_id=1,
        service_id=guard_service_id,
        name="Охрана",
        description="",
        price=100.0,
        currency="RUB",
        checked=False,
    )
    return RouteResult(segments=[segment], services=[service])


def test_guard_auto_added_only_to_rail_routes():
    required = CargoCheck(sanctions_status="not_sanctioned", guard_status="required")
    rail_route = _route_with_guard("RAIL", guard_service_id=7)
    sea_route = _route_with_guard("SEA", guard_service_id=7)

    apply_guard_to_routes([rail_route, sea_route], required, guard_service_id=7)

    assert rail_route.services[0].checked is True
    assert sea_route.services[0].checked is False


def test_request_normalizes_cargo_codes_preserving_leading_zeros():
    request = CalculateFormRequest(
        dispatchDate=datetime.date(2024, 6, 15),
        departureInternalIds=[1],
        destinationInternalIds=[2],
        departureExternalIds=[],
        destinationExternalIds=[],
        cargoWeight=20000,
        containerType="20DC",
        cargoCodes=[" 0850 42 ", ""],
    )

    assert request.cargoCodes == ["085042"]


def test_request_rejects_non_digit_cargo_code():
    with pytest.raises(ValidationError):
        CalculateFormRequest(
            dispatchDate=datetime.date(2024, 6, 15),
            departureInternalIds=[1],
            destinationInternalIds=[2],
            departureExternalIds=[],
            destinationExternalIds=[],
            cargoWeight=20000,
            containerType="20DC",
            cargoCodes=["ABC"],
        )


@pytest.mark.asyncio
async def test_sanction_crud_rejects_duplicate_code(sqlite_db: Database):
    async with sqlite_db.session_context() as session:
        await crud_cargo_sanctions.create(
            session, CargoSanctionCreate(code="8504", sanctioned=True)
        )
        with pytest.raises(HTTPException) as duplicate:
            await crud_cargo_sanctions.create(
                session, CargoSanctionCreate(code="8504", sanctioned=False)
            )

    assert duplicate.value.status_code == 409


@pytest.mark.asyncio
async def test_guard_service_lookup_by_internal_name(sqlite_db: Database):
    async with sqlite_db.session_context() as session:
        guard = ServiceFactory(name="Охрана", internal_name="Охрана")
        session.add(guard)
        await session.commit()
        guard_id = guard.id

    from services.routes.cargo import find_guard_service_id

    with patch("services.routes.cargo.get_database", return_value=sqlite_db):
        found = await find_guard_service_id()

    assert found == guard_id
