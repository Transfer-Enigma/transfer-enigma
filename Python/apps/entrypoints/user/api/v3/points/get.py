import datetime
from typing import Annotated, Any

from fastapi import APIRouter, Depends

from entrypoints.user.api.v2.points.get import (
    _parse_point_ids,
)
from entrypoints.user.api.v2.points.get import all_departure_by_date as v2_all_departure_by_date
from entrypoints.user.api.v2.points.get import all_destination_by_date as v2_all_destination_by_date
from entrypoints.user.api.v2.points.get import truck_departure_points as v2_truck_departure_points
from entrypoints.user.api.v2.points.get import (
    truck_destination_points as v2_truck_destination_points,
)
from entrypoints.user.dependencies.auth_context import AuthContext, get_auth_context
from entrypoints.user.schemas.get_points_responses import MergedPointsDataResponse
from services.point_synonyms.apply import load_merge_synonyms
from services.points.merge import merge_synonym_points
from shared.database import get_database

router = APIRouter(prefix="/v3/points", tags=["v3", "points"])


async def _merge_synonyms(payload: dict[str, Any]) -> dict[str, Any]:
    """Fold the collected points through the SEARCH_MERGE rules.

    The v2 handlers own gathering (internal + FESCO), grouping, demo
    stripping and the error list; v3 only adds the synonym fold and its
    response field. The rules session is opened here and closed right away:
    holding one for the whole request (a ``Depends`` session) would pin a
    pool connection while the slow v2 gathering runs.
    """
    async with get_database().session_context() as session:
        rules = await load_merge_synonyms(session)
    payload["data"] = merge_synonym_points(payload["data"], rules)
    return payload


@router.get("/departures", response_model=MergedPointsDataResponse)
async def departure_points(
    date: datetime.date,
    auth: Annotated[AuthContext, Depends(get_auth_context)],
):
    payload = await v2_all_departure_by_date(date=date, auth=auth)
    return await _merge_synonyms(payload)


@router.get("/destinations", response_model=MergedPointsDataResponse)
async def destination_points(
    date: datetime.date,
    departure_point_ids: Annotated[tuple[list[int], list[str]], Depends(_parse_point_ids)],
    auth: Annotated[AuthContext, Depends(get_auth_context)],
):
    payload = await v2_all_destination_by_date(
        date=date, departure_point_ids=departure_point_ids, auth=auth
    )
    return await _merge_synonyms(payload)


@router.get("/truck-departures", response_model=MergedPointsDataResponse)
async def truck_departure_points(
    date: datetime.date,
    auth: Annotated[AuthContext, Depends(get_auth_context)],
):
    payload = await v2_truck_departure_points(date=date, auth=auth)
    return await _merge_synonyms(payload)


@router.get("/truck-destinations", response_model=MergedPointsDataResponse)
async def truck_destination_points(
    date: datetime.date,
    auth: Annotated[AuthContext, Depends(get_auth_context)],
):
    payload = await v2_truck_destination_points(date=date, auth=auth)
    return await _merge_synonyms(payload)
